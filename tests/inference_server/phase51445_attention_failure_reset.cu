#include "../../backend/platform/cuda/hybrid_attention_cuda.h"
#include "../../src/serving/native/resource_ledger.h"
#include <cuda_runtime.h>
#include <cstdlib>
#include <iostream>
#include <vector>
using namespace neurx::cuda::hybrid;
namespace neurx::cuda::hybrid { void* neurx_test_last_attention_constructor_allocation(); uintptr_t neurx_test_last_attention_owner(); }
int main() {
  AttentionConfig c{4,1,1,4,4,8,2,10000.,1e-5,false,1,1};
  AttentionWeights w{std::vector<float>(32,.1f),std::vector<float>(16,.1f),std::vector<float>(16,.1f),std::vector<float>(16,.1f),std::vector<float>(4,1.f),std::vector<float>(4,1.f)};
  uintptr_t owner; void* ptr; CudaAllocationLedger::Id id; bool failed=false;
  {
    FullAttentionSession session(c,w,1ULL<<20,0);
    owner=neurx_test_last_attention_owner(); ptr=neurx_test_last_attention_constructor_allocation();
    id=cuda_allocation_ledger().last_for_address(reinterpret_cast<uintptr_t>(ptr));
    setenv("NEURX_TEST_GROUP_RECORD_FAILURE","1",1);
    try { session.forward(std::vector<float>(4,1.f),0); } catch (...) { failed=true; }
    unsetenv("NEURX_TEST_GROUP_RECORD_FAILURE");
    if(!failed || cuda_allocation_ledger().state(id)!=CudaAllocationLedger::State::QUARANTINED) return 1;
    bool reset_denied=false,forward_denied=false;
    try { session.reset(); } catch (...) { reset_denied=true; }
    try { session.forward(std::vector<float>(4,1.f),0); } catch (...) { forward_denied=true; }
    if(!reset_denied || !forward_denied) { std::cerr << "FAIL quarantined attention accepted reset or reuse\n"; return 3; }
  }
  cudaPointerAttributes attr{};
  if(cuda_allocation_ledger().outstanding(owner)!=16 || cudaPointerGetAttributes(&attr,ptr)!=cudaSuccess || attr.type!=cudaMemoryTypeDevice) return 2;
  std::cout << "PASS simulated group event-record failure quarantines attention, rejects reset and reuse, and retains allocations\n";
}
