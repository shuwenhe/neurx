#pragma once
#include "mla_cpu.h"
namespace neurx::glm47 {
struct LayerMlaWeights {const float* input_norm;size_t input_norm_count;MlaWeights attention;const float* ffn_norm;size_t ffn_norm_count;bool use_moe;MatrixView dense_gate,dense_up,dense_down;MoeWeights moe;};
struct LayerMlaTrace {std::vector<float> normalized_input,attention_residual,normalized_ffn,feed_forward,output;MlaTrace attention;MoeTrace moe;};
void layer_mla_step(const MlaConfig& config,const LayerMlaWeights& weights,size_t layer,const float* input,size_t position,MlaCache& cache,size_t top_k,float expert_scaling,float layer_norm_epsilon,float* output,LayerMlaTrace* trace);
}
