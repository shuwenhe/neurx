#include "../../backend/platform/cuda/qwen35_vision_patch.h"
#include <cassert>
#include <cmath>
#include <stdexcept>
#include <vector>
using neurx::cuda::hybrid::qwen35_vision_patch_embed;
int main() {
  // Two flattened image patches, three projection channels. BF16-exact inputs.
  std::vector<float> p={1,2,3,4, 4,3,2,1};
  std::vector<float> w={1,0,-1,0, 0,1,0,-1, 1,1,1,1};
  std::vector<float> b={1,-1,0.5};
  auto out=qwen35_vision_patch_embed(p,w,b,4,3);
  const std::vector<float> expected={-1,-3,10.5, 3,1,10.5};
  assert(out == expected);
  bool bad=false;
  try { (void)qwen35_vision_patch_embed({1},w,b,4,3); }
  catch (const std::invalid_argument&) {bad=true;}
  assert(bad);
  bad=false;
  try { (void)qwen35_vision_patch_embed(p,w,{1},4,3); }
  catch (const std::invalid_argument&) {bad=true;}
  assert(bad);
}
