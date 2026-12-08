#pragma once
#include <cstddef>
#include <cstdint>
#include <functional>
#include <memory>
#include <vector>
#include "hybrid_decoder_layer.h"
#include "hybrid_moe_layer.h"
#include "../../../src/runtime/model/hybrid_config.h"

namespace neurx::cuda::hybrid {
// One complete Qwen3.5-MoE decoder layer = mixer half (Phase A) then MoE half:
//   r1 = x;  h = inputLN(x);           h = mixer(h);  attn = r1 + h
//   r2 = attn; h = postAttnLN(attn);   h = MoE(h);    out  = r2 + h
// Composition of HybridDecoderLayer and MoEDecoderLayer. The caller owns
// checkpoint binding and selects the precision policy for each half.
struct CompleteLayerTrace {
  std::vector<float> mixer_normed;  // input_layernorm output
  std::vector<float> mixer;         // mixer block output, before the first residual
  std::vector<float> attn_output;   // r1 + mixer, i.e. the MoE-half input
  std::vector<float> moe_normed;    // post_attention_layernorm output
  std::vector<float> moe;           // MoE block output, before the second residual
  std::vector<float> output;        // r2 + MoE, the layer output
};

class CompleteDecoderLayer {
 public:
  CompleteDecoderLayer(std::unique_ptr<HybridDecoderLayer> mixer,
                       std::unique_ptr<MoEDecoderLayer> moe, int hidden);
  ~CompleteDecoderLayer();
  CompleteDecoderLayer(const CompleteDecoderLayer&) = delete;
  CompleteDecoderLayer& operator=(const CompleteDecoderLayer&) = delete;

  neurx::runtime::model::MixerKind kind() const;
  int length() const;
  void reset();
  CompleteLayerTrace forward(const std::vector<float>& input, int position,
                             const std::function<ExpertWeights(int32_t)>& expert_loader,
                             bool trace = false, const Qwen35MropePositions* positions = nullptr);
  uint64_t allocated_bytes() const;
  size_t decode_cache_slots() const;
  bool try_enable_decode_cache(int entries);

 private:
  std::unique_ptr<HybridDecoderLayer> mixer_;
  std::unique_ptr<MoEDecoderLayer> moe_;
  int hidden_;
};
}  // namespace neurx::cuda::hybrid
