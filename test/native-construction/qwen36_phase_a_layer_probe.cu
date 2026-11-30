// Phase A synthetic probe: builds a single hybrid decoder sub-layer (input
// RMSNorm -> mixer -> residual) for Gated DeltaNet and Gated Full Attention and
// drives both through the identical HybridDecoderLayer::forward entry. No real
// model weights are loaded; every tensor comes from the JSON fixture on stdin.
#include "../../backend/platform/cuda/hybrid_attention_cuda.h"
#include "../../backend/platform/cuda/hybrid_decoder_layer.h"
#include "../../backend/platform/cuda/hybrid_deltanet_cuda.h"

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

std::unique_ptr<HybridDecoderLayer> build_full(const json& j, uint64_t owner) {
  AttentionConfig c{j.at("hidden"), j.at("qh"),   j.at("kh"),    j.at("dim"), j.at("rotary"),
                    j.at("context"), j.at("chunk"), j.at("theta"), j.at("eps")};
  AttentionWeights w;
  w.qg = vec(j, "qg");
  w.k = vec(j, "k");
  w.v = vec(j, "v");
  w.o = vec(j, "o");
  w.qnorm = vec(j, "qnorm");
  w.knorm = vec(j, "knorm");
  uint64_t budget = j.value("budget", uint64_t(256) << 20);
  uint64_t headroom = j.value("headroom", uint64_t(256) << 20);
  auto mixer = std::make_unique<FullAttentionSession>(c, w, budget, headroom);
  return std::make_unique<HybridDecoderLayer>(std::move(mixer), vec(j, "input_ln"), c.hidden,
                                              c.max_chunk, c.epsilon, owner);
}

std::unique_ptr<HybridDecoderLayer> build_delta(const json& j, uint64_t owner) {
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
  uint64_t budget = j.value("budget", uint64_t(256) << 20);
  uint64_t headroom = j.value("headroom", uint64_t(256) << 20);
  auto mixer = std::make_unique<DeltaNetSession>(c, w, budget, headroom);
  return std::make_unique<HybridDecoderLayer>(std::move(mixer), vec(j, "input_ln"), c.hidden,
                                              c.max_chunk, c.epsilon, owner);
}

json run_calls(HybridDecoderLayer& layer, const json& calls) {
  json out = json::array();
  for (const auto& call : calls) {
    try {
      if (call.contains("reset")) {
        layer.reset();
        out.push_back({{"reset", true}});
        continue;
      }
      auto trace = layer.forward(vec(call, "x"), call.at("position"), true);
      out.push_back({{"output", trace.output},
                     {"normed", trace.normed},
                     {"mixer", trace.mixer},
                     {"length", layer.length()},
                     {"kind", kind_name(layer.kind())}});
    } catch (const std::exception& error) {
      out.push_back({{"error", error.what()}, {"length", layer.length()}});
    }
  }
  return out;
}
}  // namespace

int main() {
  try {
    json j;
    std::cin >> j;

    // Unified dispatch: one forward entry drives both mixer kinds, dispatched by
    // the model's layer_types. Each entry builds its own layer and runs calls[0].
    if (j.value("unified", false)) {
      auto layer_types = j.at("layer_types").get<std::vector<std::string>>();
      const auto& delta = j.at("delta");
      const auto& full = j.at("full");
      auto x = vec(j.at("calls").at(0), "x");
      json layers = json::array();
      uint64_t owner = 1;
      bool wrong_kind = false;
      for (const auto& type : layer_types) {
        std::unique_ptr<HybridDecoderLayer> layer =
            type == "full_attention" ? build_full(full, owner) : build_delta(delta, owner);
        auto trace = layer->forward(x, 0, true);
        if (kind_name(layer->kind()) != type) wrong_kind = true;
        layers.push_back({{"requested", type},
                          {"kind", kind_name(layer->kind())},
                          {"output", trace.output},
                          {"normed", trace.normed},
                          {"mixer", trace.mixer},
                          {"length", layer->length()}});
        ++owner;
      }
      std::cout << json({{"layers", layers}, {"dispatch_consistent", !wrong_kind}}).dump() << '\n';
      return 0;
    }

    std::string type = j.at("type");
    auto layer = type == "full_attention" ? build_full(j, 101) : build_delta(j, 202);
    json result = {{"calls", run_calls(*layer, j.at("calls"))},
                   {"allocated", layer->allocated_bytes()},
                   {"kind", kind_name(layer->kind())}};
    std::cout << result.dump() << '\n';
    return 0;
  } catch (const std::exception& error) {
    std::cout << json({{"error", error.what()}}).dump() << '\n';
    return 1;
  }
}
