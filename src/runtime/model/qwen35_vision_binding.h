#pragma once
#include "mapped_weight_store.h"
#include <cstdint>
#include <string>

namespace neurx::runtime::model {
struct Qwen35VisionConfig {
  uint64_t depth, hidden_size, intermediate_size, num_heads, in_channels;
  uint64_t out_hidden_size, patch_size, spatial_merge_size, temporal_patch_size;
  uint64_t num_position_embeddings;
};

// Validates and leases visual tensors only. It does not execute the encoder.
class Qwen35VisionBinding {
 public:
  static Qwen35VisionBinding open(const std::string& directory);
  const Qwen35VisionConfig& config() const { return config_; }
  uint64_t tensor_count() const { return tensor_count_; }
  TensorSlice tensor(const std::string& relative_name) const;
 private:
  Qwen35VisionBinding(Qwen35VisionConfig config, MappedWeightStore store, uint64_t count);
  Qwen35VisionConfig config_;
  MappedWeightStore store_;
  uint64_t tensor_count_;
};
}
