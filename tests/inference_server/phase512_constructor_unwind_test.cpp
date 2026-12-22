#include "../../backend/platform/cuda/retain_on_cuda_failure.h"
#include <cassert>
#include <memory>
#include <stdexcept>

struct SimulatedCudaFailure {};
struct AllocationOwner {
  explicit AllocationOwner(int& destructions) : destructions(destructions) {}
  ~AllocationOwner() { ++destructions; }
  int& destructions;
};

int main() {
  int destructions = 0;
  AllocationOwner* retained = nullptr;
  try {
    auto owner = std::make_unique<AllocationOwner>(destructions);
    retained = owner.get();
    retain_on_cuda_failure<SimulatedCudaFailure>(owner, [] { throw SimulatedCudaFailure{}; });
    assert(false);
  } catch (const SimulatedCudaFailure&) {}
  assert(destructions == 0);
  delete retained; // Host test owns the deliberately retained stand-in.
  assert(destructions == 1);

  try {
    auto owner = std::make_unique<AllocationOwner>(destructions);
    retain_on_cuda_failure<SimulatedCudaFailure>(owner, [] { throw std::runtime_error("host failure"); });
    assert(false);
  } catch (const std::runtime_error&) {}
  assert(destructions == 2);

  {
    auto owner = std::make_unique<AllocationOwner>(destructions);
    retain_on_cuda_failure<SimulatedCudaFailure>(owner, [] {});
    assert(owner != nullptr);
  }
  assert(destructions == 3);
}
