#include "../../backend/platform/cuda/hybrid_attention_cuda.h"
#include <cuda_runtime.h>
#include <cassert>
#include <cstdlib>
#include <iostream>
#include <vector>
using namespace neurx::cuda::hybrid;
namespace neurx::cuda::hybrid { void* neurx_test_last_attention_positions(); }
int main() {
  AttentionConfig c{4, 1, 1, 4, 4, 8, 2, 10000., 1e-5, false, 1, 1};
  AttentionWeights w{std::vector<float>(32,.1f), std::vector<float>(16,.1f),
                     std::vector<float>(16,.1f), std::vector<float>(16,.1f),
                     std::vector<float>(4,1.f), std::vector<float>(4,1.f)};
  Qwen35MropePositions positions{{0},{0},{0}};
  FullAttentionSession s(c,w,1ULL<<20,0);
  const auto baseline = s.allocated_bytes();
  setenv("NEURX_TEST_MROPE_OWNERSHIP_FAILURE", "1", 1);
  bool rejected = false;
  try { s.forward(std::vector<float>(4,.1f),0,false,&positions); }
  catch (const std::exception&) { rejected = true; }
  unsetenv("NEURX_TEST_MROPE_OWNERSHIP_FAILURE");
  if (!rejected) { std::cerr << "FAIL missing ownership was not rejected\n"; return 1; }
  if (s.allocated_bytes() != baseline + 3*sizeof(int)) {
    std::cerr << "FAIL unverified allocation was not retained\n"; return 1;
  }
  cudaPointerAttributes attr{};
  if (cudaPointerGetAttributes(&attr, neurx_test_last_attention_positions()) != cudaSuccess ||
      attr.type != cudaMemoryTypeDevice) {
    std::cerr << "FAIL position pointer is no longer a device allocation\n"; return 1;
  }
  bool reset_rejected = false;
  try { s.reset(); } catch (const std::exception&) { reset_rejected = true; }
  if (!reset_rejected) { std::cerr << "FAIL ownership failure did not quarantine\n"; return 1; }
  std::cout << "PASS: missing ownership retains temporary and quarantines attention session\n";
}
