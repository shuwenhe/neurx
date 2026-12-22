#include "../../backend/platform/cuda/cuda_resource_use.cuh"

#include <cuda_runtime.h>
#include <chrono>
#include <condition_variable>
#include <exception>
#include <iostream>
#include <mutex>
#include <thread>

using namespace std::chrono_literals;
using Mode = CudaAllocationLedger::AccessMode;
using State = CudaAllocationLedger::State;

__global__ void touch_operands(int* first, int* second) { *first = 12; *second = 34; }

static void cuda_check(cudaError_t status) {
  if (status != cudaSuccess) throw std::runtime_error(cudaGetErrorString(status));
}

int main() {
  try {
    int device = 0;
    cuda_check(cudaGetDevice(&device));
    cudaStream_t stream = nullptr;
    cuda_check(cudaStreamCreateWithFlags(&stream, cudaStreamNonBlocking));
    int *first = nullptr, *second = nullptr;
    cuda_check(cudaMalloc(&first, sizeof(int)));
    cuda_check(cudaMalloc(&second, sizeof(int)));
    CudaAllocationLedger ledger;
    constexpr uintptr_t owner = 43;
    const auto first_id = ledger.register_allocation(reinterpret_cast<uintptr_t>(first), owner, device, sizeof(int), true);
    const auto second_id = ledger.register_allocation(reinterpret_cast<uintptr_t>(second), owner, device, sizeof(int), true);
    if (!first_id || !second_id) throw std::runtime_error("registration failed");

    CudaResourceTransaction transaction(ledger, device, stream,
        {{first_id, owner, first, Mode::WRITE}, {second_id, owner, second, Mode::WRITE}});
    std::mutex mutex;
    std::condition_variable cv;
    bool entered = false, unblock = false, quarantine_done = false, quarantine_ok = false;
    bool release_denied = false, callback_timed_out = false, callback_launched = false;
    bool submission_rejected = false, submission_completed = false;
    std::exception_ptr worker_error;

    std::thread submitter([&] {
      try {
        cuda_check(cudaSetDevice(device));
        try {
          transaction.submit([&](CudaScopedGroupAccess& access) {
            {
              std::unique_lock<std::mutex> lock(mutex);
              entered = true;
              cv.notify_all();
              if (!cv.wait_for(lock, 10s, [&] { return unblock; })) callback_timed_out = true;
            }
            access.launch([&](void* const* ptr, cudaStream_t s) {
              touch_operands<<<1, 1, 0, s>>>(static_cast<int*>(ptr[0]), static_cast<int*>(ptr[1]));
              cuda_check(cudaGetLastError());
              callback_launched = true;
            });
          });
          transaction.complete();
          submission_completed = true;
        } catch (const std::runtime_error&) {
          submission_rejected = true;
        }
      } catch (...) { worker_error = std::current_exception(); }
    });

    bool callback_entered;
    {
      std::unique_lock<std::mutex> lock(mutex);
      callback_entered = cv.wait_for(lock, 5s, [&] { return entered; });
    }
    std::thread quarantiner([&] {
      const bool quarantined = ledger.quarantine(first_id, owner, "concurrent quarantine test");
      // This callback must never execute while the allocation is quarantined.
      const bool released = ledger.release(first_id, owner, [] { return true; });
      std::lock_guard<std::mutex> lock(mutex);
      quarantine_ok = quarantined;
      release_denied = !released;
      quarantine_done = true;
      cv.notify_all();
    });
    bool quarantine_before_release = false;
    {
      std::unique_lock<std::mutex> lock(mutex);
      if (callback_entered) quarantine_before_release = cv.wait_for(lock, 2s, [&] { return quarantine_done; });
      unblock = true;
      cv.notify_all();
    }
    submitter.join();
    quarantiner.join();
    if (worker_error) std::rethrow_exception(worker_error);
    // The kernel may have been submitted even when publication fails. Waiting
    // here makes inspection safe, without treating quarantine as completion.
    cuda_check(cudaStreamSynchronize(stream));
    const State first_state = ledger.state(first_id), second_state = ledger.state(second_id);
    cudaPointerAttributes first_attr{}, second_attr{};
    const bool first_retained = cudaPointerGetAttributes(&first_attr, first) == cudaSuccess && first_attr.type == cudaMemoryTypeDevice;
    const bool second_retained = cudaPointerGetAttributes(&second_attr, second) == cudaSuccess && second_attr.type == cudaMemoryTypeDevice;
    const bool final_first_denied = !ledger.release(first_id, owner, [] { return true; });
    const bool final_second_denied = !ledger.release(second_id, owner, [] { return true; });
    cuda_check(cudaStreamDestroy(stream));

    const bool pass = callback_entered && !callback_timed_out && quarantine_before_release && quarantine_ok &&
        release_denied && callback_launched && submission_rejected && !submission_completed &&
        first_state == State::QUARANTINED && second_state == State::QUARANTINED &&
        first_retained && second_retained && final_first_denied && final_second_denied;
    if (!pass) {
      std::cerr << "FAIL: entered=" << callback_entered << " timeout=" << callback_timed_out
                << " quarantine_before_release=" << quarantine_before_release << " quarantine_ok=" << quarantine_ok
                << " early_release_denied=" << release_denied << " kernel_launched=" << callback_launched
                << " submission_rejected=" << submission_rejected << " submission_completed=" << submission_completed
                << " states=" << static_cast<int>(first_state) << ',' << static_cast<int>(second_state)
                << " retained=" << first_retained << ',' << second_retained
                << " final_release_denied=" << final_first_denied << ',' << final_second_denied << '\n';
      return 1;
    }
    std::cout << "PASS: concurrent quarantine prevents publication and retains both CUDA allocations\n";
    return 0;
  } catch (const std::exception& error) {
    std::cerr << "ERROR: " << error.what() << '\n';
    return 2;
  }
}
