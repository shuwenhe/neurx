#include "../../backend/platform/cuda/qwen35_real_layer.h"

#include <algorithm>
#include <cmath>
#include <iostream>
#include <fstream>
#include <stdexcept>

using namespace neurx::cuda::hybrid;

// Repeated and partially overlapping routes must share uploads without
// changing the per-token BF16 accumulation order.
void check_prefill_expert_reuse() {
  MoEConfig config{4, 4, 2, 2, 2, true, 4};
  MoEWeights weights{{1,0,0,0, 1,1,0,0, 0,1,0,0, -1,-1,0,0},
                     std::vector<float>(4), std::vector<float>(8),
                     std::vector<float>(8), std::vector<float>(8)};
  config.immutable_experts = true;
  MoESession moe(config, weights, 8ULL << 20, 0);
  const std::vector<float> input{1,0,1,0, 0,1,1,0, 1,1,1,0};
  int reads = 0;
  const auto load = [&](int32_t id) {
    ++reads;
    ExpertWeights e;
    e.gate_up = std::vector<float>(16, 0.125f * (id + 1));
    e.down = std::vector<float>(8, 0.25f);
    return e;
  };
  const auto expected = moe.forward(input, load, true).output;
  if (reads != 6) throw std::runtime_error("unexpected trace loader count");
  reads = 0;
  const auto actual = moe.forward(input, load, false).output;
  if (actual != expected || reads != 3)
    throw std::runtime_error("prefill did not reuse expert uploads with identical outputs");

  MoESession no_room(config, weights, moe.allocated_bytes(), 0);
  if (no_room.try_enable_decode_cache(2))
    throw std::runtime_error("decode cache exceeded the available device budget");

  config.immutable_experts = false;
  MoESession mutable_moe(config, weights, 8ULL << 20, 0);
  reads = 0;
  if (mutable_moe.forward(input, load, false).output != expected || reads != 6)
    throw std::runtime_error("prefill changed the mutable expert callback contract");

  config.immutable_experts = true;
  config.decode_cache_entries = 2;
  MoESession cached(config, weights, 8ULL << 20, 0);
  const std::vector<float> first(input.begin(), input.begin() + 4);
  const std::vector<float> second(input.begin() + 4, input.begin() + 8);
  const auto first_expected = moe.forward(first, load, true).output;
  const auto second_expected = moe.forward(second, load, true).output;
  reads = 0;
  if (cached.forward(first, load, false).output != first_expected || reads != 2)
    throw std::runtime_error("cold decode expert cache differs");
  if (cached.forward(first, load, false).output != first_expected || reads != 2)
    throw std::runtime_error("decode expert cache failed to reuse immutable weights");
  if (cached.forward(second, load, false).output != second_expected || reads != 3)
    throw std::runtime_error("decode cache failed to reuse the overlapping route");
  if (cached.forward(first, load, false).output != first_expected || reads != 5)
    throw std::runtime_error("decode cache did not evict least recently used weights");

  MoESession seeded(config, weights, 8ULL << 20, 0);
  const std::vector<float> last(input.end() - 4, input.end());
  const auto last_expected = moe.forward(last, load, true).output;
  reads = 0;
  if (seeded.forward(input, load, false).output != expected || reads != 3)
    throw std::runtime_error("seeding changed grouped prefill output or read count");
  if (seeded.forward(last, load, false).output != last_expected || reads != 3)
    throw std::runtime_error("grouped prefill did not preserve the final row's experts for decode");
  if (seeded.forward(input, load, false).output != expected || reads != 4)
    throw std::runtime_error("warm prefill did not reuse exactly the final row's experts");
}

int main(int argc, char** argv) {
  try {
    check_prefill_expert_reuse();
    if (argc != 2 && argc != 4)
      throw std::invalid_argument("expected checkpoint directory [model trace path, layer trace path]");
    const auto binding = neurx::runtime::model::Qwen35CheckpointBinding::open(argv[1]);
    const auto& config = binding.config();
    const auto full = std::find(config.layer_types.begin(), config.layer_types.end(),
                               neurx::runtime::model::MixerKind::full_attention);
    if (full == config.layer_types.end()) throw std::runtime_error("missing full attention");
    if (argc == 4) {
      std::ifstream model_trace(argv[2], std::ios::binary);
      std::ofstream layer_trace(argv[3], std::ios::binary);
      for (const size_t index : {size_t{0}, size_t(full - config.layer_types.begin()),
                                 config.layer_types.size() - 1}) {
        std::vector<float> input(2 * config.hidden_size);
        if (index == 0) {
          const auto first = read_qwen35_bf16(binding.embedding_row(42));
          const auto second = read_qwen35_bf16(binding.embedding_row(43));
          std::copy(first.begin(), first.end(), input.begin());
          std::copy(second.begin(), second.end(), input.begin() + config.hidden_size);
        } else {
          model_trace.seekg((index - 1) * input.size() * sizeof(float));
          model_trace.read(reinterpret_cast<char*>(input.data()), input.size() * sizeof(float));
          if (!model_trace) throw std::runtime_error("cannot read previous native hidden state");
        }
        auto layer = bind_qwen35_layer(binding, index, 8, 2, 512ULL << 20, 512ULL << 20);
        const auto result = layer->forward(input, 0, [&](int32_t id) {
          return read_qwen35_expert(binding, index, id);
        }, true);
        for (const auto* stage : {&result.mixer_normed, &result.mixer, &result.attn_output,
                                  &result.moe_normed, &result.moe, &result.output})
          layer_trace.write(reinterpret_cast<const char*>(stage->data()), stage->size() * sizeof(float));
        if (!layer_trace) throw std::runtime_error("cannot write layer trace");
      }
      return 0;
    }
    for (const size_t index : {size_t{0}, size_t(full - config.layer_types.begin())}) {
      auto layer = bind_qwen35_layer(binding, index, 8, 2, 512ULL << 20, 512ULL << 20);
      auto input = read_qwen35_bf16(binding.embedding_row(42));
      input.resize(2 * config.hidden_size);
      const auto next = read_qwen35_bf16(binding.embedding_row(43));
      std::copy(next.begin(), next.end(), input.begin() + config.hidden_size);
      const auto load = [&](int32_t id) { return read_qwen35_expert(binding, index, id); };
      const auto prefill = layer->forward(input, 0, load).output;
      layer->reset();
      const auto first = layer->forward({input.begin(), input.begin() + config.hidden_size}, 0, load).output;
      const auto second = layer->forward(next, 1, load).output;
      if (prefill.size() != input.size() || first.size() != next.size() ||
          second.size() != next.size() || layer->length() != 2)
        throw std::runtime_error("wrong output shape or session length");
      float max_error = 0;
      for (size_t i = 0; i < prefill.size(); ++i) {
        const auto incremental = i < first.size() ? first[i] : second[i - first.size()];
        if (!std::isfinite(prefill[i]) || !std::isfinite(incremental))
          throw std::runtime_error("nonfinite layer output");
        max_error = std::max(max_error, std::abs(prefill[i] - incremental));
      }
      if (max_error > 1e-5f) throw std::runtime_error("prefill and decode diverge");
      std::cout << index << " max_abs=" << max_error << " device_bytes="
                << layer->allocated_bytes() << '\n';
    }
  } catch (const std::exception& e) {
    std::cerr << e.what() << '\n';
    return 1;
  }
}
