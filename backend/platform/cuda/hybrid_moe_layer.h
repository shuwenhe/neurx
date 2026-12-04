#pragma once
#include <cstddef>
#include <cstdint>
#include <functional>
#include <memory>
#include <vector>
#include "hybrid_moe_bf16.h"

namespace neurx::cuda::hybrid {
// Qwen3.5-MoE decoder MLP half (the sparse-MoE half of one decoder layer):
//   residual = x
//   h        = RMSNorm(x, post_attention_layernorm_weight)
//   h        = SparseMoE(h)     // router top-k + routed experts + shared expert
//   out      = residual + h
// Reuses MoESession (BF16 expert/router storage, FP32 accumulation) for the MoE
// block and the shared rms_norm / add_in_place kernels for the post-attention
// norm and residual (computed in FP32). This is the MLP half only; it performs
// no attention, no runtime registration, and loads no real checkpoint.
struct MoELayerTrace {
  std::vector<float> normed;  // post_attention_layernorm output (trace only)
  std::vector<float> moe;     // MoE block output before the residual add (trace only)
  std::vector<float> output;  // residual + MoE, always returned
};

class MoEDecoderLayer {
 public:
  MoEDecoderLayer(std::unique_ptr<MoESession> moe, const std::vector<float>& post_attention_ln,
                  int hidden, int max_rows, double epsilon, bool bf16 = false);
  ~MoEDecoderLayer();
  MoEDecoderLayer(const MoEDecoderLayer&) = delete;
  MoEDecoderLayer& operator=(const MoEDecoderLayer&) = delete;

  // input is [rows * hidden] row-major; experts are supplied lazily per id.
  MoELayerTrace forward(const std::vector<float>& input,
                        const std::function<ExpertWeights(int32_t)>& expert_loader,
                        bool trace = false);
  uint64_t allocated_bytes() const;
  size_t decode_cache_slots() const;
  bool try_enable_decode_cache(int entries);

 private:
  struct Impl;
  std::unique_ptr<Impl> impl_;
};
}  // namespace neurx::cuda::hybrid
