#include "../../backend/platform/cuda/hybrid_attention_cuda.h"
#include <cuda_runtime.h>
#include <cstdlib>
#include <iostream>
#include <string>
#include <vector>
using namespace neurx::cuda::hybrid;
namespace neurx::cuda::hybrid { void* neurx_test_last_attention_constructor_allocation(); }
int main() {
  AttentionConfig c{4,1,1,4,4,8,2,10000.,1e-5,false,1,1};
  AttentionWeights w{std::vector<float>(32,.1f),std::vector<float>(16,.1f),
                     std::vector<float>(16,.1f),std::vector<float>(16,.1f),
                     std::vector<float>(4,1.f),std::vector<float>(4,1.f)};
  setenv("NEURX_TEST_ATTENTION_CONSTRUCTOR_CUDA_FAILURE", "1", 1);
  bool rejected=false;
  try { FullAttentionSession s(c,w,1ULL<<20,0); }
  catch (const std::exception& e) { rejected=std::string(e.what())=="injected CUDA failure after weight upload"; }
  unsetenv("NEURX_TEST_ATTENTION_CONSTRUCTOR_CUDA_FAILURE");
  auto ptr=neurx_test_last_attention_constructor_allocation();
  cudaPointerAttributes attr{};
  if (!rejected || !ptr || cudaPointerGetAttributes(&attr,ptr)!=cudaSuccess || attr.type!=cudaMemoryTypeDevice) {
    std::cerr << "FAIL partial constructor allocation was not retained\n"; return 1;
  }
  std::cout << "PASS simulated CUDA failure retained partial constructor allocation\n";
}
