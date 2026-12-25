#pragma once
#include <cstddef>
#include <cstdint>
namespace neurx::glm47 {
void decode_q5_0(const uint8_t* block, float* output);
void decode_q6_k(const uint8_t* block, float* output);
// GGUF row-major matrix [rows, columns], no output/input overlap.
void quant_matvec(uint32_t type, const uint8_t* weights, size_t bytes, size_t rows, size_t columns, const float* input, float* output);
void quant_matmul(uint32_t type, const uint8_t* weights, size_t bytes, size_t rows, size_t columns, const float* inputs, size_t batch, float* outputs);
void rms_norm(const float* input, const float* weights, float* output, size_t n, float epsilon);
void softmax(const float* input, float* output, size_t n);
// Single head, visible prefix length is at most stored token count.
void causal_attention(const float* query, const float* keys, const float* values, size_t stored, size_t visible, size_t key_dim, size_t value_dim, float scale, float* output);
// Sigmoid router with selection-only correction bias and normalized weights.
void route_experts(const float* logits, const float* bias, size_t count, size_t top_k, float scale, size_t* ids, float* weights);
}
