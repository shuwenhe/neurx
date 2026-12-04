#pragma once
#include <cstddef>
#include <cstdint>
#include <cuda_runtime_api.h>
#include <functional>
#include <memory>
#include <vector>

namespace neurx::cuda::hybrid {
// Low-level launcher; caller validates dimensions and owns device lifetimes.
void launch_router_bf16(const void* input, const void* weights, float* output,
                        int tokens, int hidden, int experts, cudaStream_t stream);
struct MoEConfig {
  int hidden=0;
  int experts=0;
  int top_k=0;
  int intermediate=0;
  int shared_intermediate=0;
  bool round_intermediates=false;
  int max_tokens=0;
  // Both prefill and decode reuse require the loader to supply immutable
  // weights for each expert ID throughout the session.
  bool immutable_experts=false;
  int decode_cache_entries=0;
};
struct MoEWeights {
  std::vector<float> router;
  std::vector<float> shared_gate;
  std::vector<float> shared_gate_proj;
  std::vector<float> shared_up_proj;
  std::vector<float> shared_down_proj;
};
struct ExpertWeights {
  std::vector<float> gate_up;
  std::vector<float> down;
  std::vector<uint16_t> gate_up_bits;
  std::vector<uint16_t> down_bits;
};
struct MoETrace {
  std::vector<float> router_logits;
  std::vector<int32_t> top_indices;
  std::vector<float> top_weights;
  std::vector<float> first_expert_gate;
  std::vector<float> first_expert_up;
  std::vector<float> first_expert_silu;
  std::vector<float> first_expert_down;
  std::vector<float> first_shared_gate;
  std::vector<float> first_shared_pre_gate;
  std::vector<float> first_shared_up;
  std::vector<float> first_shared_down;
  std::vector<float> routed_output;
  std::vector<float> shared_output;
  std::vector<float> output;
};
class MoESession {
 public:
  MoESession(const MoEConfig& config,const MoEWeights& weights,uint64_t budget,uint64_t headroom);
  ~MoESession();
  MoETrace forward(const std::vector<float>& input,
                   const std::function<ExpertWeights(int32_t)>& expert_loader, bool trace = true);
  uint64_t allocated_bytes() const;
  size_t decode_cache_slots() const;
  bool try_enable_decode_cache(int entries);
 private:
  struct Impl;
  std::unique_ptr<Impl> impl_;
};
}

