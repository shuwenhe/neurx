#pragma once
#include "moe_cpu.h"
namespace neurx::glm47 {
// Exact single-visible-token attention reduction only: softmax has weight 1.
// This does not calculate Q/K or provide multi-token MLA, RoPE, or a KV cache.
struct SingleTokenLayerWeights {
 const float* attention_norm; size_t attention_norm_size;
 MatrixView kv_a; const float* kv_norm; size_t kv_norm_size;
 MatrixView value_b, attention_output;
 const float* ffn_norm; size_t ffn_norm_size;
 MoeWeights moe;
};
struct SingleTokenTrace { std::vector<float> normalized_input, kv, attention, attention_residual, normalized_ffn, moe, output; MoeTrace routing; };
void layer_single_token(const SingleTokenLayerWeights& weights,const float* input,size_t hidden,size_t top_k,float scaling,float norm_epsilon,float latent_epsilon,float* output,SingleTokenTrace* trace);
}
