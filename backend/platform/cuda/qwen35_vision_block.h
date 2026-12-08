#pragma once
#include "../../../src/runtime/model/qwen35_vision_binding.h"
#include <cstddef>
#include <vector>
namespace neurx::cuda::hybrid {
// One visual transformer block over one image in spatial-merge patch order.
std::vector<float> qwen35_vision_block(const neurx::runtime::model::Qwen35VisionBinding& model,
    size_t layer,const std::vector<float>& input,int grid_height,int grid_width);
}
