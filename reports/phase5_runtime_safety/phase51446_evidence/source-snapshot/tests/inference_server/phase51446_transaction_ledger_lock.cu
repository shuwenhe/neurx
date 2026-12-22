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

__global__ void store_value(int* value, int data) { *value = data; }

static void cuda_check(cudaError_t status) {
  if (status != cudaSuccess) throw std::runtime_error(cudaGetErrorString(status));
}

int main() {
  try {
    int device = 0;
    cuda_check(cudaGetDevice(&device));
    cudaStream_t stream = nullptr;
    cuda_check(cudaStreamCreateWithFlags(&stream, cudaStreamNonBlocking));
    int *target = nullptr, *independent = nullptr;
    cuda_check(cudaMalloc(&target, sizeof(int)));
    cuda_check(cudaMalloc(&independent, sizeof(int)));
    CudaAllocationLedger ledger;
    constexpr uintptr_t owner = 42;
    const auto target_id = ledger.register_allocation(reinterpret_cast<uintptr_t>(target), owner, device, sizeof(int), true);
    const auto independent_id = ledger.register_allocation(reinterpret_cast<uintptr_t>(independent), owner, device, sizeof(int), true);
    if (!target_id || !independent_id) throw std::runtime_error("registration failed");

    // Give the independent allocation a completed lease so it can be released.
    {
      CudaResourceTransaction init(ledger, device, stream, {{independent_id, owner, independent, Mode::WRITE}});
      init.submit([](CudaScopedGroupAccess& access) {
        access.launch([](void* const* ptr, cudaStream_t s) {
          store_value<<<1, 1, 0, s>>>(static_cast<int*>(ptr[0]), 7);
          cuda_check(cudaGetLastError());
        });
      });
      init.complete();
    }

    CudaResourceTransaction transaction(ledger, device, stream, {{target_id, owner, target, Mode::WRITE}});
    std::mutex mutex;
    std::condition_variable cv;
    bool entered = false, release_callback = false, query_done = false, callback_timed_out = false;
    CudaAllocationLedger::State observed = CudaAllocationLedger::State::QUARANTINED;
    std::exception_ptr submit_error;
    std::thread submitter([&] {
      try {
        cuda_check(cudaSetDevice(device));
        transaction.submit([&](CudaScopedGroupAccess& access) {
          {
            std::unique_lock<std::mutex> lock(mutex);
            entered = true;
            cv.notify_all();
            if (!cv.wait_for(lock, 10s, [&] { return release_callback; })) callback_timed_out = true;
          }
          access.launch([](void* const* ptr, cudaStream_t s) {
            store_value<<<1, 1, 0, s>>>(static_cast<int*>(ptr[0]), 42);
            cuda_check(cudaGetLastError());
          });
        });
        transaction.complete();
      } catch (...) { submit_error = std::current_exception(); }
    });

    bool callback_entered = false;
    {
      std::unique_lock<std::mutex> lock(mutex);
      callback_entered = cv.wait_for(lock, 5s, [&] { return entered; });
    }
    std::thread query([&] {
      auto result = ledger.state(independent_id);
      std::lock_guard<std::mutex> lock(mutex);
      observed = result;
      query_done = true;
      cv.notify_all();
    });
    bool query_before_release = false;
    {
      std::unique_lock<std::mutex> lock(mutex);
      if (callback_entered) query_before_release = cv.wait_for(lock, 2s, [&] { return query_done; });
      release_callback = true;
      cv.notify_all();
    }
    submitter.join();
    query.join();
    if (submit_error) std::rethrow_exception(submit_error);

    int result = 0;
    cuda_check(cudaMemcpy(&result, target, sizeof(result), cudaMemcpyDeviceToHost));
    const bool target_released = ledger.release(target_id, owner, [&] { return cudaFree(target) == cudaSuccess; });
    const bool independent_released = ledger.release(independent_id, owner, [&] { return cudaFree(independent) == cudaSuccess; });
    cuda_check(cudaStreamDestroy(stream));
    if (!callback_entered || callback_timed_out || !query_before_release ||
        observed != CudaAllocationLedger::State::COMPLETED || result != 42 ||
        !target_released || !independent_released) {
      std::cerr << "FAIL: entered=" << callback_entered << " timeout=" << callback_timed_out
                << " independent_query_before_release=" << query_before_release
                << " kernel_value=" << result << " target_released=" << target_released
                << " independent_released=" << independent_released << '\n';
      return 1;
    }
    std::cout << "PASS: independent ledger query completed during CUDA submission callback\n";
    return 0;
  } catch (const std::exception& error) {
    std::cerr << "ERROR: " << error.what() << '\n';
    return 2;
  }
}
