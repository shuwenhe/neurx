#pragma once
#include <cstdint>
#include <memory>
#include <vector>
#include "hybrid_attention_cuda.h"
#include "hybrid_deltanet_cuda.h"
#include "hybrid_deltanet_bf16.h"
#include "../../../src/runtime/model/hybrid_config.h"

namespace neurx::cuda::hybrid {
// One Qwen3.5-MoE hybrid decoder sub-layer (the token-mixer half only):
//   residual = x
//   h        = RMSNorm(x, input_layernorm_weight)
//   h        = mixer(h)          // Gated DeltaNet or Gated Full Attention
//   out      = residual + h
// The mixer is dispatched through MixerState, so a single forward() entry drives
// both MixerKind::linear_attention and MixerKind::full_attention. This is the
// mixer sub-layer assembly only: it deliberately excludes the post-attention
// RMSNorm and MoE/MLP half (Phase B) and performs no runtime registration.
// B=1 FP32 correctness baseline reusing the existing FP32 mixer sessions and the
// shared rms_norm / add_in_place device kernels. No BF16 arithmetic claim.
struct DecoderLayerTrace {
  std::vector<float> normed;  // input_layernorm output (trace only)
  std::vector<float> mixer;   // mixer output before the residual add (trace only)
  std::vector<float> output;  // residual + mixer, always returned
};

class HybridDecoderLayer {
 public:
  HybridDecoderLayer(std::unique_ptr<FullAttentionSession> mixer,
                     const std::vector<float>& input_layernorm, int hidden,
                     int max_rows, double epsilon, uint64_t owner, bool bf16 = false);
  HybridDecoderLayer(std::unique_ptr<DeltaNetSession> mixer,
                     const std::vector<float>& input_layernorm, int hidden,
                     int max_rows, double epsilon, uint64_t owner);
  HybridDecoderLayer(std::unique_ptr<DeltaNetBF16Session> mixer,
                     const std::vector<float>& input_layernorm, int hidden,
                     int max_rows, double epsilon, uint64_t owner);
  ~HybridDecoderLayer();
  HybridDecoderLayer(const HybridDecoderLayer&) = delete;
  HybridDecoderLayer& operator=(const HybridDecoderLayer&) = delete;

  neurx::runtime::model::MixerKind kind() const;
  int length() const;
  void reset();
  // position must equal the current length; input is [rows * hidden] row-major.
  DecoderLayerTrace forward(const std::vector<float>& input, int position,
                            bool trace = false, const Qwen35MropePositions* positions = nullptr);
  uint64_t allocated_bytes() const;

 private:
  struct Impl;
  std::unique_ptr<Impl> impl_;
};
}  // namespace neurx::cuda::hybrid
