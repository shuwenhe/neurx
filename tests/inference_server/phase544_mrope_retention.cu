#include "../../backend/platform/cuda/hybrid_attention_cuda.h"
#include <cassert>
#include <cstdlib>
#include <iostream>
#include <vector>
using namespace neurx::cuda::hybrid;
int main() {
  AttentionConfig c{4, 1, 1, 4, 4, 8, 2, 10000., 1e-5, false, 1, 1};
  AttentionWeights w{std::vector<float>(32, .1f), std::vector<float>(16, .1f),
                     std::vector<float>(16, .1f), std::vector<float>(16, .1f),
                     std::vector<float>(4, 1.f), std::vector<float>(4, 1.f)};
  Qwen35MropePositions p{{0}, {0}, {0}};
  {
    FullAttentionSession s(c, w, 1ULL<<20, 0);
    auto before = s.allocated_bytes();
    Qwen35MropePositions bad{{0,1}, {0}, {0}};
    bool rejected = false;
    try { s.forward(std::vector<float>(4,.1f), 0, false, &bad); }
    catch (const std::invalid_argument&) { rejected = true; }
    assert(rejected);
    s.forward(std::vector<float>(4,.1f), 0, false, &p);
    assert(s.allocated_bytes() == before);
    std::cout << "PASS normal temporary release\n";
  }
  {
    FullAttentionSession s(c, w, 1ULL<<20, 0);
    auto before = s.allocated_bytes();
    setenv("NEURX_TEST_MROPE_SYNC_FAILURE", "1", 1);
    bool failed = false;
    try { s.forward(std::vector<float>(4,.1f), 0, false, &p); }
    catch (const std::exception&) { failed = true; }
    unsetenv("NEURX_TEST_MROPE_SYNC_FAILURE");
    assert(failed);
    assert(s.allocated_bytes() == before + 3*sizeof(int));
    bool reset_rejected = false;
    try { s.reset(); } catch (const std::exception&) { reset_rejected = true; }
    assert(reset_rejected);
    std::cout << "PASS unresolved temporary retained\n";
  }
}
