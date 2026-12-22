#include "../../backend/platform/cuda/hybrid_attention_cuda.h"
#include "../../src/serving/native/resource_ledger.h"
#include <cuda_runtime.h>
#include <iostream>
#include <vector>
using namespace neurx::cuda::hybrid;
namespace neurx::cuda::hybrid { void* neurx_test_last_attention_constructor_allocation(); uintptr_t neurx_test_last_attention_owner(); }
int main() {
  AttentionConfig c{4,1,1,4,4,8,2,10000.,1e-5,false,1,1};
  AttentionWeights w{std::vector<float>(32,.1f),std::vector<float>(16,.1f),std::vector<float>(16,.1f),std::vector<float>(16,.1f),std::vector<float>(4,1.f),std::vector<float>(4,1.f)};
  CudaAllocationLedger::Id id=0; void* ptr=nullptr; uintptr_t owner=0;
  {
    FullAttentionSession session(c,w,1ULL<<20,0);
    ptr=neurx_test_last_attention_constructor_allocation();
    id=cuda_allocation_ledger().last_for_address(reinterpret_cast<uintptr_t>(ptr));
    owner=neurx_test_last_attention_owner();
    if (cuda_allocation_ledger().outstanding(owner)!=16) { std::cerr << "FAIL not all 16 persistent allocations registered\n"; return 1; }
    if (!id) { std::cerr << "FAIL persistent weight not registered\n"; return 1; }
    session.forward(std::vector<float>(4,1.f),0);
    session.forward(std::vector<float>(4,1.f),1);
    session.reset();
    session.forward(std::vector<float>(4,1.f),0);
  }
  cudaPointerAttributes attr{};
  auto pointer_status=cudaPointerGetAttributes(&attr,ptr);
  if (cuda_allocation_ledger().outstanding(owner)!=0 || cuda_allocation_ledger().state(id)!=CudaAllocationLedger::State::RELEASED || (pointer_status==cudaSuccess && attr.type==cudaMemoryTypeDevice)) {
    std::cerr << "FAIL persistent weight not released through ledger\n"; return 1;
  }
  std::cout << "PASS 16 persistent registrations, sequential KV reuse, reset and release\n";
}
