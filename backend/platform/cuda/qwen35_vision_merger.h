#pragma once
#include "../../../src/runtime/model/qwen35_vision_binding.h"
#include <vector>
namespace neurx::cuda::hybrid {
// Merge consecutive spatial_merge_size^2 patches into language embeddings.
std::vector<float> qwen35_vision_merger(const neurx::runtime::model::Qwen35VisionBinding& model,
                                        const std::vector<float>& input);
}
