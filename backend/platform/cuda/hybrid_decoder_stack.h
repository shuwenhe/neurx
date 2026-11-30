#pragma once
#include <cstdint>
#include <memory>
#include <vector>
#include "hybrid_decoder_layer.h"
#include "../../../src/runtime/model/hybrid_config.h"

namespace neurx::cuda::hybrid {
// Sequential stack of Phase A hybrid decoder sub-layers. Hidden states flow
// through the layers in order; every layer keeps its own mixer session (and
// therefore its own KV cache or DeltaNet recurrent state), so no mutable state
// is shared across layers or across HybridDecoderStack instances. This is the
// mixer-half stack only: it contains no MoE/MLP half (Phase C) and performs no
// runtime registration. B=1 FP32 correctness baseline reusing HybridDecoderLayer.
struct StackTrace {
  std::vector<std::vector<float>> layer_outputs;  // per-layer hidden state (trace only)
  std::vector<float> output;                      // final stack hidden state
};

class HybridDecoderStack {
 public:
  // Takes ownership of already-built layers (each built from Phase A code), plus
  // the shared hidden width and the maximum prefill chunk the layers accept.
  HybridDecoderStack(std::vector<std::unique_ptr<HybridDecoderLayer>> layers, int hidden,
                     int max_chunk);
  ~HybridDecoderStack();
  HybridDecoderStack(const HybridDecoderStack&) = delete;
  HybridDecoderStack& operator=(const HybridDecoderStack&) = delete;

  // Prefill a [rows * hidden] chunk (1 <= rows <= max_chunk) at the current
  // length; decode a single [hidden] token. Both advance every layer in lockstep.
  StackTrace prefill(const std::vector<float>& input, bool trace = false);
  StackTrace decode(const std::vector<float>& token, bool trace = false);
  void reset();

  int length() const;
  size_t layer_count() const;
  neurx::runtime::model::MixerKind kind(size_t index) const;
  uint64_t allocated_bytes() const;

 private:
  StackTrace run_chunk(const std::vector<float>& input, int rows, bool trace);
  std::vector<std::unique_ptr<HybridDecoderLayer>> layers_;
  int hidden_;
  int max_chunk_;
};
}  // namespace neurx::cuda::hybrid
