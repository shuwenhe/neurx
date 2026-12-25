#pragma once
#include <cstdint>
#include <cstddef>
namespace neurx::glm47 {
// Decode exactly one 144-byte GGML Q4_K superblock into 256 floats.
void decode_q4_k(const uint8_t* block, float* output);
// Count must be a multiple of 256; throws on invalid inputs.
float q4_k_dot(const uint8_t* blocks, const float* x, size_t count);
}
