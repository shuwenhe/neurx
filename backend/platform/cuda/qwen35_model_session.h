#pragma once

#include "../../../src/runtime/model/hybrid_config.h"
#include <memory>
#include <cstddef>
#include <vector>

namespace neurx::cuda::hybrid {

// Single-sequence CUDA session. Prefill and decode return the logits for
// the last input token. An execution failure requires reset before reuse.
// An optional prefill trace contains the layer outputs of the final chunk.
class Qwen35ModelSession {
 public:
  Qwen35ModelSession(const std::string& directory, int context, int max_chunk,
                     uint64_t device_budget, uint64_t headroom,
                     uint64_t cache_budget = 0);
  ~Qwen35ModelSession();

  const runtime::model::HybridDecoderConfig& config() const;
  std::vector<float> prefill(const std::vector<int32_t>& tokens,
                             std::vector<std::vector<float>>* last_chunk_trace = nullptr);
  std::vector<float> decode(int32_t token);
  void reset();
  int length() const;
  uint64_t allocated_bytes() const;
  std::vector<size_t> cache_layer_slots() const;
  double checkpoint_seconds() const;
  double binding_seconds() const;

 private:
  struct Impl;
  std::unique_ptr<Impl> impl_;
};

}
