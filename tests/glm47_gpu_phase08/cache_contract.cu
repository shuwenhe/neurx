#include "../../src/runtime/model/glm47/decoder_gpu.h"
#include <type_traits>
int main(){static_assert(std::is_member_function_pointer<decltype(&neurx::glm47::GlmGpuDecoder::forward_next)>::value,"cached forward required");static_assert(std::is_member_function_pointer<decltype(&neurx::glm47::GlmGpuDecoder::reset)>::value,"cache reset required");}
