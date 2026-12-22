#pragma once
#include <memory>
#include <utility>

// A CUDA failure can leave device work in flight. The owner is deliberately
// retained until process exit because destruction could free its allocations.
template<class CudaError, class Owner, class Initialize>
void retain_on_cuda_failure(std::unique_ptr<Owner>& owner, Initialize&& initialize) {
  try {
    std::forward<Initialize>(initialize)();
  } catch (const CudaError&) {
    (void)owner.release();
    throw;
  }
}
