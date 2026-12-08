#pragma once
#include <vector>
namespace neurx::cuda::hybrid {
// LayerNorm over each input row, using BF16 checkpoint scale/bias and BF16
// rounded output. Input is row-major [rows, hidden].
std::vector<float> qwen35_vision_layer_norm(const std::vector<float>& input,
    const std::vector<float>& weight, const std::vector<float>& bias,
    int hidden, float epsilon);
}
