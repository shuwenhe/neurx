#pragma once
#include "architecture_registry.h"
#include <map>
#include <string>

namespace neurx::runtime::model {
// Immutable leases into a validated checkpoint. A TensorSlice keeps the
// underlying mapping alive even after its originating binding is destroyed.
struct Qwen35LayerBinding {
  MixerKind kind;
  std::map<std::string, TensorSlice> weights;
};
struct Qwen35ExpertBinding { TensorSlice gate_up, down; };
class Qwen35CheckpointBinding {
 public:
  static Qwen35CheckpointBinding open(const std::string& directory);
  const HybridDecoderConfig& config() const { return adapter_.config(); }
  uint64_t text_tensor_count() const { return manifest_.text; }
  Qwen35LayerBinding layer(size_t index) const;
  Qwen35ExpertBinding expert(size_t layer_index, uint64_t expert_index) const;
  TensorSlice embedding_row(uint64_t token) const;
  TensorSlice final_norm() const;
  TensorSlice lm_head_rows(uint64_t first, uint64_t count) const;
 private:
  Qwen35CheckpointBinding(ModelAdapter adapter, MappedWeightStore store, WeightManifest manifest);
  ModelAdapter adapter_;
  MappedWeightStore store_;
  WeightManifest manifest_;
};
}
