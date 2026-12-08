#pragma once
#include "../../../src/runtime/model/qwen35_vision_binding.h"
#include <vector>
namespace neurx::cuda::hybrid {
// Add bilinearly interpolated learned positions in spatial-merge patch order.
std::vector<float> qwen35_vision_add_positions(const neurx::runtime::model::Qwen35VisionBinding& model,
    const std::vector<float>& patch_embeddings,int grid_height,int grid_width);
}
