#include "hybrid_complete_layer.h"

#include <stdexcept>
#include <utility>

namespace neurx::cuda::hybrid {

CompleteDecoderLayer::CompleteDecoderLayer(std::unique_ptr<HybridDecoderLayer> mixer,
                                           std::unique_ptr<MoEDecoderLayer> moe, int hidden)
    : mixer_(std::move(mixer)), moe_(std::move(moe)), hidden_(hidden) {
  if (!mixer_ || !moe_) throw std::invalid_argument("complete layer requires both halves");
  if (hidden_ <= 0) throw std::invalid_argument("invalid complete layer hidden size");
}

CompleteDecoderLayer::~CompleteDecoderLayer() = default;

neurx::runtime::model::MixerKind CompleteDecoderLayer::kind() const { return mixer_->kind(); }
int CompleteDecoderLayer::length() const { return mixer_->length(); }
void CompleteDecoderLayer::reset() { mixer_->reset(); }  // the MoE half is stateless
bool CompleteDecoderLayer::try_enable_decode_cache(int entries) {
  return moe_->try_enable_decode_cache(entries);
}
size_t CompleteDecoderLayer::decode_cache_slots() const { return moe_->decode_cache_slots(); }

uint64_t CompleteDecoderLayer::allocated_bytes() const {
  return mixer_->allocated_bytes() + moe_->allocated_bytes();
}

CompleteLayerTrace CompleteDecoderLayer::forward(
    const std::vector<float>& input, int position,
    const std::function<ExpertWeights(int32_t)>& expert_loader, bool trace,
    const Qwen35MropePositions* positions) {
  DecoderLayerTrace mixer = mixer_->forward(input, position, trace, positions);
  MoELayerTrace moe = moe_->forward(mixer.output, expert_loader, trace);

  CompleteLayerTrace result;
  result.output = std::move(moe.output);
  if (trace) {
    result.mixer_normed = std::move(mixer.normed);
    result.mixer = std::move(mixer.mixer);
    result.attn_output = std::move(mixer.output);
    result.moe_normed = std::move(moe.normed);
    result.moe = std::move(moe.moe);
  }
  return result;
}
}  // namespace neurx::cuda::hybrid
