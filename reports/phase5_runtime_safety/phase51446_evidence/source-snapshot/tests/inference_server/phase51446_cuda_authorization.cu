#include "../../backend/platform/cuda/cuda_resource_use.cuh"
#include "../../src/serving/native/request_lifecycle.h"
#include <cuda.h>
#include <cuda_runtime.h>
#include <chrono>
#include <condition_variable>
#include <iostream>
#include <mutex>
#include <stdexcept>
#include <thread>

using Mode = CudaAllocationLedger::AccessMode;
using State = RequestLifecycle::State;

static void ck(cudaError_t result) {
  if (result != cudaSuccess) throw std::runtime_error(cudaGetErrorString(result));
}
static void driver_check(CUresult result) {
  if (result != CUDA_SUCCESS) {
    const char* message = nullptr;
    cuGetErrorString(result, &message);
    throw std::runtime_error(message ? message : "CUDA driver failure");
  }
}
static void require(bool condition, const char* message) {
  if (!condition) throw std::runtime_error(message);
}
static void start(RequestLifecycle& request) {
  require(request.transition(State::AUTHENTICATED), "authentication transition");
  require(request.transition(State::QUEUED), "queue transition");
  require(request.transition(State::RUNNING), "running transition");
}
__global__ void increment(const int* input, int* output) { *output = *input + 1; }

// A device-side stream wait lets the test prove that submitted work remains
// pending. The watchdog guarantees that exceptions cannot leave the GPU gated.
struct Gate {
  int* host = nullptr;
  int* device = nullptr;
  std::mutex mutex;
  std::condition_variable cv;
  bool released = false;
  bool timed_out = false;
  std::thread watchdog;
  cudaStream_t stream;
  explicit Gate(cudaStream_t st) : stream(st) {
    ck(cudaHostAlloc(&host, sizeof(int), cudaHostAllocMapped));
    *host = 0;
    ck(cudaHostGetDevicePointer(&device, host, 0));
    watchdog = std::thread([this] {
      std::unique_lock<std::mutex> lock(mutex);
      if (!cv.wait_for(lock, std::chrono::seconds(10), [this] { return released; })) {
        timed_out = true;
        __atomic_store_n(host, 1, __ATOMIC_SEQ_CST);
      }
    });
  }
  void open() {
    std::lock_guard<std::mutex> lock(mutex);
    require(!timed_out, "gate watchdog timed out");
    __atomic_store_n(host, 1, __ATOMIC_SEQ_CST);
    released = true;
    cv.notify_all();
  }
  ~Gate() {
    {
      std::lock_guard<std::mutex> lock(mutex);
      __atomic_store_n(host, 1, __ATOMIC_SEQ_CST);
      released = true;
      cv.notify_all();
    }
    watchdog.join();
    cudaStreamSynchronize(stream);
    cudaFreeHost(host);
  }
};

static void cancelled_after_reservation(int device, cudaStream_t stream) {
  CudaAllocationLedger ledger;
  constexpr uintptr_t owner = 5144601;
  int *a = nullptr, *b = nullptr;
  ck(cudaMalloc(&a, sizeof(int)));
  ck(cudaMalloc(&b, sizeof(int)));
  auto ai = ledger.register_allocation(reinterpret_cast<uintptr_t>(a), owner, device, sizeof(int), true);
  auto bi = ledger.register_allocation(reinterpret_cast<uintptr_t>(b), owner, device, sizeof(int), true);
  require(ai && bi, "registration failed");
  RequestLifecycle request("owner", "cancel-first");
  start(request);
  bool callback = false;
  {
    CudaResourceTransaction transaction(ledger, device, stream,
        {{ai, owner, a, Mode::READ}, {bi, owner, b, Mode::WRITE}});
    require(request.cancel("owner"), "cancel rejected");
    if (request.try_authorize_submission()) {
      transaction.submit([&](CudaScopedGroupAccess& access) {
        callback = true;
        access.launch([](void* const* pointers, cudaStream_t st) {
          increment<<<1, 1, 0, st>>>(static_cast<int*>(pointers[0]), static_cast<int*>(pointers[1]));
          ck(cudaGetLastError());
        });
      });
    }
  }
  require(!callback, "cancellation lost before authorization");
  require(ledger.state(ai) == CudaAllocationLedger::State::QUARANTINED &&
          ledger.state(bi) == CudaAllocationLedger::State::QUARANTINED, "abandoned group not quarantined");
  require(!ledger.release(ai, owner, [&] { return cudaFree(a) == cudaSuccess; }) &&
          !ledger.release(bi, owner, [&] { return cudaFree(b) == cudaSuccess; }), "quarantined allocation released");
  cudaPointerAttributes attrs{};
  ck(cudaPointerGetAttributes(&attrs, a));
  require(attrs.type == cudaMemoryTypeDevice, "first allocation not retained");
  ck(cudaPointerGetAttributes(&attrs, b));
  require(attrs.type == cudaMemoryTypeDevice, "second allocation not retained");
  // Deliberately retain quarantined allocations until process exit.
  std::cout << "PASS cancellation first: no callback; both allocations quarantined and retained\n";
}

static void authorized_before_cancel(int device, cudaStream_t stream) {
  CudaAllocationLedger ledger;
  constexpr uintptr_t owner = 5144602;
  int *a = nullptr, *b = nullptr;
  ck(cudaMalloc(&a, sizeof(int)));
  ck(cudaMalloc(&b, sizeof(int)));
  int initial = 41;
  ck(cudaMemcpy(a, &initial, sizeof(initial), cudaMemcpyHostToDevice));
  auto ai = ledger.register_allocation(reinterpret_cast<uintptr_t>(a), owner, device, sizeof(int), true);
  auto bi = ledger.register_allocation(reinterpret_cast<uintptr_t>(b), owner, device, sizeof(int), true);
  require(ai && bi, "registration failed");
  cudaEvent_t started = nullptr;
  ck(cudaEventCreateWithFlags(&started, cudaEventDisableTiming));
  Gate gate(stream);
  RequestLifecycle request("owner", "commit-first");
  start(request);
  CudaResourceTransaction transaction(ledger, device, stream,
      {{ai, owner, a, Mode::READ}, {bi, owner, b, Mode::WRITE}});
  require(request.try_authorize_submission(), "authorization denied");
  require(request.cancel("owner"), "post-authorization cancellation rejected");
  require(!request.try_authorize_submission(), "later authorization allowed after cancellation");
  bool callback = false;
  transaction.submit([&](CudaScopedGroupAccess& access) {
    callback = true;
    access.launch([&](void* const* pointers, cudaStream_t st) {
      ck(cudaEventRecord(started, st));
      driver_check(cuStreamWaitValue32(reinterpret_cast<CUstream>(st),
          reinterpret_cast<CUdeviceptr>(gate.device), 1, CU_STREAM_WAIT_VALUE_EQ));
      increment<<<1, 1, 0, st>>>(static_cast<int*>(pointers[0]), static_cast<int*>(pointers[1]));
      ck(cudaGetLastError());
    });
  });
  require(callback, "authorized callback not invoked");
  auto deadline = std::chrono::steady_clock::now() + std::chrono::seconds(5);
  cudaError_t status;
  while ((status = cudaEventQuery(started)) == cudaErrorNotReady &&
         std::chrono::steady_clock::now() < deadline) std::this_thread::yield();
  require(status == cudaSuccess, "stream did not reach device gate");
  require(cudaStreamQuery(stream) == cudaErrorNotReady, "authorized kernel unexpectedly completed");
  require(!ledger.release(ai, owner, [&] { return cudaFree(a) == cudaSuccess; }) &&
          !ledger.release(bi, owner, [&] { return cudaFree(b) == cudaSuccess; }), "pending allocation released");
  cudaPointerAttributes attrs{};
  ck(cudaPointerGetAttributes(&attrs, a));
  require(attrs.type == cudaMemoryTypeDevice, "pending allocation not retained");
  gate.open();
  transaction.complete();
  int result = 0;
  ck(cudaMemcpy(&result, b, sizeof(result), cudaMemcpyDeviceToHost));
  require(result == 42, "authorized kernel produced wrong result");
  require(ledger.release(ai, owner, [&] { return cudaFree(a) == cudaSuccess; }) &&
          ledger.release(bi, owner, [&] { return cudaFree(b) == cudaSuccess; }), "completed allocation not released");
  ck(cudaEventDestroy(started));
  std::cout << "PASS authorization first: cancellation preserves gated submission through completion\n";
}

int main() {
  try {
    int device = 0;
    cudaStream_t stream = nullptr;
    ck(cudaFree(nullptr));
    ck(cudaGetDevice(&device));
    ck(cudaStreamCreateWithFlags(&stream, cudaStreamNonBlocking));
    int *a = nullptr, *b = nullptr;
    ck(cudaMalloc(&a, sizeof(int)));
    ck(cudaMalloc(&b, sizeof(int)));
    ck(cudaMemsetAsync(a, 0, sizeof(int), stream));
    increment<<<1, 1, 0, stream>>>(a, b);
    ck(cudaGetLastError());
    ck(cudaStreamSynchronize(stream));
    ck(cudaFree(a));
    ck(cudaFree(b));
    cancelled_after_reservation(device, stream);
    authorized_before_cancel(device, stream);
    ck(cudaStreamDestroy(stream));
  } catch (const std::exception& error) {
    std::cerr << "FAIL " << error.what() << '\n';
    return 1;
  }
}
