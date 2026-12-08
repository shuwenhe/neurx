#pragma once
#include <vector>
namespace neurx::cuda::hybrid {
// Independent visual MLP component; inputs and outputs are BF16-valued floats.
std::vector<float> qwen35_vision_mlp(const std::vector<float>& input,
    const std::vector<float>& fc1_weight,const std::vector<float>& fc1_bias,
    const std::vector<float>& fc2_weight,const std::vector<float>& fc2_bias,
    int hidden,int intermediate);
}
