#include "../../src/runtime/model/glm47/layer_cuda_component.h"
#include <cuda_runtime.h>
#include <stdexcept>
int main() {
  try { neurx::glm47::launch_dense_ffn(nullptr,0,nullptr,0,nullptr,0,nullptr,0,nullptr,0,nullptr,0,nullptr); }
  catch (const std::invalid_argument&) { return 0; }
  return 1;
}
