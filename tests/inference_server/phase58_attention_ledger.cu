#include "../../backend/platform/cuda/hybrid_attention_cuda.h"
#include "../../src/serving/native/resource_ledger.h"
#include <cuda_runtime.h>
#include <cstdlib>
#include <iostream>
#include <vector>
namespace neurx::cuda::hybrid { void* neurx_test_last_attention_positions(); }
using namespace neurx::cuda::hybrid;
int main() {
  AttentionConfig c{4,1,1,4,4,8,2,10000.,1e-5,false,1,1};
  AttentionWeights w{std::vector<float>(32,.1f),std::vector<float>(16,.1f),std::vector<float>(16,.1f),std::vector<float>(16,.1f),std::vector<float>(4,1.f),std::vector<float>(4,1.f)};
  Qwen35MropePositions p{{0},{0},{0}};
  {
    FullAttentionSession s(c,w,1ULL<<20,0);
    s.forward(std::vector<float>(4,.1f),0,false,&p);
    auto id=cuda_allocation_ledger().last_for_address(reinterpret_cast<uintptr_t>(neurx_test_last_attention_positions()));
    if (!id || cuda_allocation_ledger().state(id)!=CudaAllocationLedger::State::RELEASED) {
      std::cerr << "FAIL production position allocation was not ledger-released\n"; return 1;
    }
  }
  {
    FullAttentionSession s(c,w,1ULL<<20,0);
    setenv("NEURX_TEST_MROPE_SYNC_FAILURE","1",1);
    bool failed=false;
    try { s.forward(std::vector<float>(4,.1f),0,false,&p); } catch (...) { failed=true; }
    unsetenv("NEURX_TEST_MROPE_SYNC_FAILURE");
    auto ptr=neurx_test_last_attention_positions();
    auto id=cuda_allocation_ledger().last_for_address(reinterpret_cast<uintptr_t>(ptr));
    cudaPointerAttributes attr{};
    if (!failed || !id || cuda_allocation_ledger().state(id)!=CudaAllocationLedger::State::QUARANTINED ||
        cudaPointerGetAttributes(&attr,ptr)!=cudaSuccess || attr.type!=cudaMemoryTypeDevice) {
      std::cerr << "FAIL uncertain position allocation not quarantined and retained\n"; return 1;
    }
  }
  std::cout << "PASS production attention allocation ledger release and quarantine\n";
}
