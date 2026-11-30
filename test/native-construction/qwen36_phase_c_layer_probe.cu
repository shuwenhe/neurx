// Phase C synthetic probe: assemble the MoE decoder half-layer and the complete
// Qwen3.5 decoder layer (mixer half + MoE half) from synthetic weights, drive
// them, and emit every intermediate. No real checkpoint is loaded; experts are
// supplied from the JSON fixture through the lazy expert_loader callback.
#include "../../backend/platform/cuda/hybrid_attention_cuda.h"
#include "../../backend/platform/cuda/hybrid_complete_layer.h"
#include "../../backend/platform/cuda/hybrid_decoder_layer.h"
#include "../../backend/platform/cuda/hybrid_deltanet_cuda.h"
#include "../../backend/platform/cuda/hybrid_moe_bf16.h"
#include "../../backend/platform/cuda/hybrid_moe_layer.h"

#include <cuda_runtime.h>
#include <nlohmann/json.hpp>

#include <iostream>
#include <memory>
#include <stdexcept>
#include <string>
#include <vector>

using nlohmann::json;
using namespace neurx::cuda::hybrid;
namespace model = neurx::runtime::model;

namespace {
std::vector<float> vec(const json& j, const char* key) {
  return j.at(key).get<std::vector<float>>();
}
std::string kind_name(model::MixerKind kind) {
  return kind == model::MixerKind::full_attention ? "full_attention" : "linear_attention";
}

std::unique_ptr<HybridDecoderLayer> build_mixer_layer(const json& j, uint64_t owner) {
  std::string type = j.at("type");
  auto input_ln = vec(j, "input_ln");
  uint64_t budget = j.value("budget", uint64_t(256) << 20);
  uint64_t headroom = j.value("headroom", uint64_t(256) << 20);
  if (type == "full_attention") {
    AttentionConfig c{j.at("hidden"), j.at("qh"),   j.at("kh"),    j.at("dim"), j.at("rotary"),
                      j.at("context"), j.at("chunk"), j.at("theta"), j.at("eps")};
    AttentionWeights w{vec(j, "qg"), vec(j, "k"), vec(j, "v"),
                       vec(j, "o"),  vec(j, "qnorm"), vec(j, "knorm")};
    auto mixer = std::make_unique<FullAttentionSession>(c, w, budget, headroom);
    return std::make_unique<HybridDecoderLayer>(std::move(mixer), input_ln, c.hidden, c.max_chunk,
                                                c.epsilon, owner);
  }
  DeltaConfig c{j.at("hidden"), j.at("kh"),    j.at("vh"),      j.at("kd"), j.at("vd"),
                j.at("conv"),   j.at("context"), j.at("chunk"), j.at("eps")};
  DeltaWeights w;
  w.qkv = vec(j, "qkv");
  w.z = vec(j, "z");
  w.a = vec(j, "a");
  w.b = vec(j, "b");
  w.conv = vec(j, "conv_weight");
  w.alog = vec(j, "alog");
  w.dt = vec(j, "dt");
  w.norm = vec(j, "norm");
  w.out = vec(j, "out");
  auto mixer = std::make_unique<DeltaNetSession>(c, w, budget, headroom);
  return std::make_unique<HybridDecoderLayer>(std::move(mixer), input_ln, c.hidden, c.max_chunk,
                                              c.epsilon, owner);
}

// Pre-parsed expert bank backing the lazy loader handed to MoESession.
struct ExpertBank {
  std::vector<std::vector<float>> gate_up;
  std::vector<std::vector<float>> down;
  std::function<ExpertWeights(int32_t)> loader() const {
    return [this](int32_t e) -> ExpertWeights {
      if (e < 0 || size_t(e) >= gate_up.size()) throw std::invalid_argument("expert id out of range");
      return ExpertWeights{gate_up[e], down[e]};
    };
  }
};

ExpertBank build_expert_bank(const json& j) {
  ExpertBank bank;
  for (const auto& e : j.at("experts_gate_up")) bank.gate_up.push_back(e.get<std::vector<float>>());
  for (const auto& e : j.at("experts_down")) bank.down.push_back(e.get<std::vector<float>>());
  return bank;
}

std::unique_ptr<MoEDecoderLayer> build_moe_layer(const json& j, int max_rows) {
  MoEConfig c{j.at("hidden"), j.at("experts"), j.at("top_k"), j.at("intermediate"),
              j.at("shared_intermediate")};
  MoEWeights w{vec(j, "router"), vec(j, "shared_gate"), vec(j, "shared_gate_proj"),
               vec(j, "shared_up_proj"), vec(j, "shared_down_proj")};
  uint64_t budget = j.value("budget", uint64_t(256) << 20);
  uint64_t headroom = j.value("headroom", uint64_t(256) << 20);
  auto session = std::make_unique<MoESession>(c, w, budget, headroom);
  return std::make_unique<MoEDecoderLayer>(std::move(session), vec(j, "post_attn_ln"), c.hidden,
                                           max_rows, j.at("eps").get<double>());
}
}  // namespace

int main() {
  try {
    json j;
    std::cin >> j;
    std::string mode = j.at("mode");

    if (mode == "moe") {
      int max_rows = j.value("max_rows", 8);
      auto layer = build_moe_layer(j, max_rows);
      ExpertBank bank = build_expert_bank(j);
      auto loader = bank.loader();
      json calls = json::array();
      for (const auto& call : j.at("calls")) {
        try {
          auto t = layer->forward(vec(call, "x"), loader, true);
          calls.push_back({{"normed", t.normed}, {"moe", t.moe}, {"output", t.output}});
        } catch (const std::exception& error) {
          calls.push_back({{"error", error.what()}});
        }
      }
      std::cout << json({{"mode", "moe"}, {"calls", calls},
                         {"allocated", layer->allocated_bytes()}})
                       .dump()
                << '\n';
      return 0;
    }

    // Complete layer: mixer half + MoE half.
    const json& mixer_spec = j.at("mixer");
    const json& moe_spec = j.at("moe");
    int chunk = mixer_spec.at("chunk");
    auto mixer = build_mixer_layer(mixer_spec, 1);
    auto moe = build_moe_layer(moe_spec, chunk);
    int hidden = mixer_spec.at("hidden");
    CompleteDecoderLayer layer(std::move(mixer), std::move(moe), hidden);
    ExpertBank bank = build_expert_bank(moe_spec);
    auto loader = bank.loader();

    json calls = json::array();
    for (const auto& call : j.at("calls")) {
      try {
        if (call.contains("reset")) {
          layer.reset();
          calls.push_back({{"reset", true}, {"length", layer.length()}});
          continue;
        }
        auto t = layer.forward(vec(call, "x"), call.at("position"), loader, true);
        calls.push_back({{"mixer_normed", t.mixer_normed}, {"mixer", t.mixer},
                         {"attn_output", t.attn_output}, {"moe_normed", t.moe_normed},
                         {"moe", t.moe}, {"output", t.output}, {"length", layer.length()},
                         {"kind", kind_name(layer.kind())}});
      } catch (const std::exception& error) {
        calls.push_back({{"error", error.what()}, {"length", layer.length()}});
      }
    }
    std::cout << json({{"mode", "complete"}, {"calls", calls},
                       {"kind", kind_name(layer.kind())},
                       {"allocated", layer.allocated_bytes()}})
                     .dump()
              << '\n';
    return 0;
  } catch (const std::exception& error) {
    std::cout << json({{"error", error.what()}}).dump() << '\n';
    return 1;
  }
}
