#include "qwen35_checkpoint_binding.h"
#include <stdexcept>
#include <utility>

namespace neurx::runtime::model {
namespace {
std::string layer_prefix(size_t index) {
  return "model.language_model.layers." + std::to_string(index) + ".";
}
}
Qwen35CheckpointBinding::Qwen35CheckpointBinding(ModelAdapter adapter, MappedWeightStore store, WeightManifest manifest)
  : adapter_(std::move(adapter)), store_(std::move(store)), manifest_(std::move(manifest)) {}
Qwen35CheckpointBinding Qwen35CheckpointBinding::open(const std::string& directory) {
  auto adapter = ArchitectureRegistry::resolve(directory);
  auto store = MappedWeightStore::open(directory);
  auto manifest = adapter.validate(store);
  return Qwen35CheckpointBinding(std::move(adapter), std::move(store), std::move(manifest));
}
Qwen35LayerBinding Qwen35CheckpointBinding::layer(size_t index) const {
  if (index >= config().layer_types.size()) throw std::out_of_range("layer index out of range");
  const auto prefix = layer_prefix(index);
  Qwen35LayerBinding result{config().layer_types[index], {}};
  auto it = manifest_.roles.lower_bound(prefix);
  for (; it != manifest_.roles.end() && it->first.compare(0, prefix.size(), prefix) == 0; ++it) {
    if (it->second == WeightRole::executed_text)
      result.weights.emplace(it->first.substr(prefix.size()), store_.tensor(it->first));
  }
  return result;
}
Qwen35ExpertBinding Qwen35CheckpointBinding::expert(size_t layer_index, uint64_t expert_index) const {
  if (layer_index >= config().layer_types.size()) throw std::out_of_range("layer index out of range");
  if (expert_index >= config().moe.experts) throw std::out_of_range("expert index out of range");
  const auto prefix = layer_prefix(layer_index) + "mlp.experts.";
  return {store_.expert(prefix + "gate_up_proj", expert_index), store_.expert(prefix + "down_proj", expert_index)};
}
TensorSlice Qwen35CheckpointBinding::embedding_row(uint64_t token) const {
  if (token >= config().vocab_size) throw std::out_of_range("token index out of range");
  return store_.rows("model.language_model.embed_tokens.weight", token, 1);
}
TensorSlice Qwen35CheckpointBinding::final_norm() const { return store_.tensor("model.language_model.norm.weight"); }
TensorSlice Qwen35CheckpointBinding::lm_head_rows(uint64_t first, uint64_t count) const {
  return store_.rows("lm_head.weight", first, count);
}
}
