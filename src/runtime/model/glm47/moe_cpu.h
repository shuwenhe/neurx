#pragma once
#include <cstddef>
#include <cstdint>
#include <vector>
namespace neurx::glm47 {
// Expert matrices have GGUF dimensions [columns, rows, experts]. The mapped
// memory and bias must outlive the call and remain immutable.
struct MatrixView { const uint8_t* data; size_t bytes; uint32_t type; size_t rows, columns, experts; };
struct MoeWeights {
 MatrixView router; const float* bias; size_t bias_count;
 MatrixView expert_gate, expert_up, expert_down;
 MatrixView shared_gate, shared_up, shared_down;
};
struct MoeTrace { std::vector<float> logits, weights; std::vector<size_t> selected; };
void moe_forward(const MoeWeights& weights, const float* input, size_t hidden, size_t top_k, float scaling, float* output, MoeTrace* trace);
}
