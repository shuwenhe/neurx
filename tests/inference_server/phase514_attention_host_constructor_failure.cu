#include "../../backend/platform/cuda/hybrid_attention_cuda.h"
#include <cuda_runtime.h>
#include <iostream>
#include <stdexcept>
#include <vector>
using namespace neurx::cuda::hybrid;
namespace neurx::cuda::hybrid { void* neurx_test_last_attention_constructor_allocation(); }
int main() {
  AttentionConfig c{4,1,1,4,4,8,2,10000.,1e-5,false,1,1};
  AttentionWeights w{std::vector<float>(32,.1f),{},std::vector<float>(16,.1f),
                     std::vector<float>(16,.1f),std::vector<float>(4,1.f),std::vector<float>(4,1.f)};
  bool rejected=false;
  try { FullAttentionSession s(c,w,1ULL<<20,0); }
  catch (const std::invalid_argument&) { rejected=true; }
  auto p=neurx_test_last_attention_constructor_allocation();
  cudaPointerAttributes attr{};
  if (!rejected || !p || cudaPointerGetAttributes(&attr,p)!=cudaSuccess || attr.type!=cudaMemoryTypeDevice) {
    std::cerr << "FAIL host exception released previously uploaded attention allocation\n"; return 1;
  }
  std::cout << "PASS host exception retained previously uploaded attention allocation\n";
}
