#pragma once
#include <vector>
namespace neurx::cuda::hybrid {
// Unbatched image attention over a single spatial grid in merged-patch order.
// Float buffers contain BF16-rounded activations/weights. Uses full attention.
std::vector<float> qwen35_vision_attention(const std::vector<float>& input,
    const std::vector<float>& qkv_weight,const std::vector<float>& qkv_bias,
    const std::vector<float>& proj_weight,const std::vector<float>& proj_bias,
    int grid_height,int grid_width,int merge_size,int heads,int hidden);
}
