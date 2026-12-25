#pragma once
#include "moe_cpu.h"
#include <vector>
namespace neurx::glm47 {
// Interleaved RoPE pairs, frequencies theta^(-2i/d). No scaling variant.
void rope_interleaved(float* values,size_t dim,size_t position,double theta);
struct MlaConfig { size_t hidden,heads,q_rank,kv_rank,nonrotary,rotary,value_dim,context; double rope_base; float norm_epsilon,attention_scale; };
struct MlaWeights { MatrixView q_a; const float* q_norm; size_t q_norm_count; MatrixView q_b,kv_a; const float* kv_norm; size_t kv_norm_count; MatrixView k_b,v_b,out; };
class MlaCache {
 public:
  MlaCache(size_t layer,size_t capacity,size_t latent,size_t rotary);
  size_t size() const {return size_;} size_t capacity() const {return capacity_;} size_t layer() const {return layer_;}
  size_t allocated_bytes() const {return (latent_.size()+rotary_.size())*sizeof(float);}
  void reset() noexcept {size_=0;}
  void rewind(size_t position);
 private:
  size_t layer_,capacity_,latent_dim_,rotary_dim_,size_=0; std::vector<float> latent_,rotary_;
  friend void mla_step(const MlaConfig&,const MlaWeights&,size_t,const float*,size_t,MlaCache&,float*,struct MlaTrace*);
};
struct MlaTrace {std::vector<float> query,latent,rotary_key,scores,probabilities,output;};
// Single position append; cache and weights remain unchanged on validation or compute failure.
void mla_step(const MlaConfig&,const MlaWeights&,size_t layer,const float* input,size_t position,MlaCache&,float* output,MlaTrace* trace);
}
