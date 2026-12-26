#include "../../src/runtime/model/glm47/decoder_gpu.h"
#include <type_traits>
int main() {
 static_assert(!std::is_copy_constructible<neurx::glm47::GlmGpuDecoder>::value,"decoder ownership must not copy");
 static_assert(std::is_default_constructible<neurx::glm47::GpuTensorBuffer>::value,"GPU buffer descriptor must be constructible");
}
