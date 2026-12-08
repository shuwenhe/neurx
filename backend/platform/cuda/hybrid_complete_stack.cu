#include "hybrid_complete_stack.h"

#include <stdexcept>
#include <utility>

namespace neurx::cuda::hybrid {

CompleteDecoderStack::CompleteDecoderStack(
    std::vector<std::unique_ptr<CompleteDecoderLayer>> layers,
    std::vector<std::function<ExpertWeights(int32_t)>> loaders, int hidden, int max_chunk)
    : layers_(std::move(layers)), loaders_(std::move(loaders)), hidden_(hidden),
      max_chunk_(max_chunk) {
  if (layers_.empty()) throw std::invalid_argument("stack requires at least one layer");
  if (loaders_.size() != layers_.size())
    throw std::invalid_argument("one expert loader per layer is required");
  if (hidden_ <= 0 || max_chunk_ <= 0) throw std::invalid_argument("invalid stack dimensions");
  for (const auto& layer : layers_)
    if (!layer) throw std::invalid_argument("null layer in stack");
  for (const auto& loader : loaders_)
    if (!loader) throw std::invalid_argument("null expert loader in stack");
  int base = layers_.front()->length();
  for (const auto& layer : layers_)
    if (layer->length() != base) throw std::invalid_argument("layers start at different lengths");
}

CompleteDecoderStack::~CompleteDecoderStack() = default;

size_t CompleteDecoderStack::layer_count() const { return layers_.size(); }

neurx::runtime::model::MixerKind CompleteDecoderStack::kind(size_t index) const {
  if (index >= layers_.size()) throw std::out_of_range("layer index out of range");
  return layers_[index]->kind();
}

int CompleteDecoderStack::length() const { return layers_.front()->length(); }

uint64_t CompleteDecoderStack::allocated_bytes() const {
  uint64_t total = 0;
  for (const auto& layer : layers_) total += layer->allocated_bytes();
  return total;
}

void CompleteDecoderStack::reset() {
  for (auto& layer : layers_) layer->reset();
}

CompleteStackTrace CompleteDecoderStack::run_chunk(const std::vector<float>& input, int rows,
                                                   bool trace, const Qwen35MropePositions* positions) {
  int position = layers_.front()->length();
  for (const auto& layer : layers_)
    if (layer->length() != position)
      throw std::runtime_error("stack layers desynchronized before chunk");

  CompleteStackTrace result;
  if (trace) result.layer_outputs.reserve(layers_.size());
  std::vector<float> hidden = input;
  for (size_t i = 0; i < layers_.size(); ++i) {
    CompleteLayerTrace layer = layers_[i]->forward(hidden, position, loaders_[i], false, positions);
    hidden = std::move(layer.output);
    if (hidden.size() != size_t(rows) * hidden_)
      throw std::runtime_error("layer output shape mismatch");
    if (trace) result.layer_outputs.push_back(hidden);
  }

  int advanced = position + rows;
  for (const auto& layer : layers_)
    if (layer->length() != advanced)
      throw std::runtime_error("stack layers desynchronized after chunk");

  result.output = std::move(hidden);
  return result;
}

CompleteStackTrace CompleteDecoderStack::prefill(const std::vector<float>& input, bool trace, const Qwen35MropePositions* positions) {
  if (input.empty() || input.size() % hidden_) throw std::invalid_argument("prefill shape mismatch");
  int rows = int(input.size() / hidden_);
  if (rows > max_chunk_) throw std::invalid_argument("prefill chunk exceeds capacity");
  return run_chunk(input, rows, trace, positions);
}

CompleteStackTrace CompleteDecoderStack::decode(const std::vector<float>& token, bool trace, const Qwen35MropePositions* positions) {
  if (token.size() != size_t(hidden_)) throw std::invalid_argument("decode token shape mismatch");
  return run_chunk(token, 1, trace, positions);
}
}  // namespace neurx::cuda::hybrid
