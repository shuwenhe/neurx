#include "../../src/runtime/model/glm47/output_head_gpu.h"
#include <type_traits>
int main(){static_assert(!std::is_copy_constructible<neurx::glm47::GlmGpuOutputHead>::value,"output head owns GPU allocations");}
