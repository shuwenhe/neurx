#pragma once
#include <vector>
namespace neurx::cuda::hybrid {
// Project flattened, normalized patches [patches, patch_width] with row-major
// BF16 checkpoint weights [hidden, patch_width] and bias [hidden]. The result
// is returned as floats containing BF16-rounded values. Does not execute the
// rest of the vision encoder.
std::vector<float> qwen35_vision_patch_embed(const std::vector<float>& pixels,
    const std::vector<float>& weights, const std::vector<float>& bias,
    int patch_width, int hidden);
}
