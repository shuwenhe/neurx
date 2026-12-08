#pragma once
#include <cstdint>
#include <functional>
#include <memory>
#include <vector>
#include "hybrid_complete_layer.h"
#include "hybrid_moe_bf16.h"
#include "../../../src/runtime/model/hybrid_config.h"

namespace neurx::cuda::hybrid {
// Sequential stack of complete Qwen3.5 decoder layers (each = mixer half + MoE
// half). Hidden states flow through the layers in order; every layer keeps its
// own mixer session (KV cache / DeltaNet state) and its own MoE session, so no
// mutable state is shared across layers or across stacks. Each layer carries its
// own expert loader (its experts). The caller binds layer weights and owns the outer token/logits session.
struct CompleteStackTrace {
  std::vector<std::vector<float>> layer_outputs;  // per complete-layer output (trace only)
  std::vector<float> output;                      // final stack hidden state
};

class CompleteDecoderStack {
 public:
  CompleteDecoderStack(std::vector<std::unique_ptr<CompleteDecoderLayer>> layers,
                       std::vector<std::function<ExpertWeights(int32_t)>> loaders, int hidden,
                       int max_chunk);
  ~CompleteDecoderStack();
  CompleteDecoderStack(const CompleteDecoderStack&) = delete;
  CompleteDecoderStack& operator=(const CompleteDecoderStack&) = delete;

  CompleteStackTrace prefill(const std::vector<float>& input, bool trace = false, const Qwen35MropePositions* positions = nullptr);
  CompleteStackTrace decode(const std::vector<float>& token, bool trace = false, const Qwen35MropePositions* positions = nullptr);
  void reset();

  int length() const;
  size_t layer_count() const;
  neurx::runtime::model::MixerKind kind(size_t index) const;
  uint64_t allocated_bytes() const;

 private:
  CompleteStackTrace run_chunk(const std::vector<float>& input, int rows, bool trace, const Qwen35MropePositions* positions);
  std::vector<std::unique_ptr<CompleteDecoderLayer>> layers_;
  std::vector<std::function<ExpertWeights(int32_t)>> loaders_;
  int hidden_;
  int max_chunk_;
};
}  // namespace neurx::cuda::hybrid
