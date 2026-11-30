#include "hybrid_decoder_stack.h"

#include <stdexcept>
#include <utility>

namespace neurx::cuda::hybrid {

HybridDecoderStack::HybridDecoderStack(std::vector<std::unique_ptr<HybridDecoderLayer>> layers,
                                       int hidden, int max_chunk)
    : layers_(std::move(layers)), hidden_(hidden), max_chunk_(max_chunk) {
  if (layers_.empty()) throw std::invalid_argument("stack requires at least one layer");
  if (hidden_ <= 0 || max_chunk_ <= 0) throw std::invalid_argument("invalid stack dimensions");
  for (const auto& layer : layers_)
    if (!layer) throw std::invalid_argument("null layer in stack");
  // Every layer must start aligned so the shared position stays well defined.
  int base = layers_.front()->length();
  for (const auto& layer : layers_)
    if (layer->length() != base) throw std::invalid_argument("layers start at different lengths");
}

HybridDecoderStack::~HybridDecoderStack() = default;

size_t HybridDecoderStack::layer_count() const { return layers_.size(); }

neurx::runtime::model::MixerKind HybridDecoderStack::kind(size_t index) const {
  if (index >= layers_.size()) throw std::out_of_range("layer index out of range");
  return layers_[index]->kind();
}

int HybridDecoderStack::length() const { return layers_.front()->length(); }

uint64_t HybridDecoderStack::allocated_bytes() const {
  uint64_t total = 0;
  for (const auto& layer : layers_) total += layer->allocated_bytes();
  return total;
}

void HybridDecoderStack::reset() {
  for (auto& layer : layers_) layer->reset();
}

StackTrace HybridDecoderStack::run_chunk(const std::vector<float>& input, int rows, bool trace) {
  // All layers share one sequence position because they advance together.
  int position = layers_.front()->length();
  for (const auto& layer : layers_)
    if (layer->length() != position)
      throw std::runtime_error("stack layers desynchronized before chunk");

  StackTrace result;
  if (trace) result.layer_outputs.reserve(layers_.size());
  std::vector<float> hidden = input;
  for (auto& layer : layers_) {
    DecoderLayerTrace layer_trace = layer->forward(hidden, position, false);
    hidden = std::move(layer_trace.output);
    if (hidden.size() != size_t(rows) * hidden_)
      throw std::runtime_error("layer output shape mismatch");
    if (trace) result.layer_outputs.push_back(hidden);
  }

  // The chunk is consistent only if every layer advanced by the same amount.
  int advanced = position + rows;
  for (const auto& layer : layers_)
    if (layer->length() != advanced)
      throw std::runtime_error("stack layers desynchronized after chunk");

  result.output = std::move(hidden);
  return result;
}

StackTrace HybridDecoderStack::prefill(const std::vector<float>& input, bool trace) {
  if (input.empty() || input.size() % hidden_) throw std::invalid_argument("prefill shape mismatch");
  int rows = int(input.size() / hidden_);
  if (rows > max_chunk_) throw std::invalid_argument("prefill chunk exceeds capacity");
  return run_chunk(input, rows, trace);
}

StackTrace HybridDecoderStack::decode(const std::vector<float>& token, bool trace) {
  if (token.size() != size_t(hidden_)) throw std::invalid_argument("decode token shape mismatch");
  return run_chunk(token, 1, trace);
}
}  // namespace neurx::cuda::hybrid
