// Phase D synthetic probe: assemble a CompleteDecoderStack (mixer+MoE per layer)
// from per-layer synthetic weights and drive prefill/decode/reset. Each layer
// owns its experts (supplied from the fixture via a per-layer lazy loader). No
// real checkpoint is loaded. A second mode builds two stacks for isolation.
#include "../../backend/platform/cuda/hybrid_attention_cuda.h"
#include "../../backend/platform/cuda/hybrid_complete_layer.h"
#include "../../backend/platform/cuda/hybrid_complete_stack.h"
#include "../../backend/platform/cuda/hybrid_decoder_layer.h"
#include "../../backend/platform/cuda/hybrid_deltanet_cuda.h"
#include "../../backend/platform/cuda/hybrid_moe_bf16.h"
#include "../../backend/platform/cuda/hybrid_moe_layer.h"

#include <cuda_runtime.h>
#include <nlohmann/json.hpp>

#include <chrono>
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

std::unique_ptr<ExpertBank> build_expert_bank(const json& j) {
  auto bank = std::make_unique<ExpertBank>();
  for (const auto& e : j.at("experts_gate_up")) bank->gate_up.push_back(e.get<std::vector<float>>());
  for (const auto& e : j.at("experts_down")) bank->down.push_back(e.get<std::vector<float>>());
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

// Holds the per-layer expert banks alive for the stack's lifetime.
struct StackBundle {
  std::unique_ptr<CompleteDecoderStack> stack;
  std::vector<std::unique_ptr<ExpertBank>> banks;
};

StackBundle build_stack(const json& j) {
  int hidden = j.at("hidden");
  int max_chunk = j.at("max_chunk");
  std::vector<std::unique_ptr<CompleteDecoderLayer>> layers;
  std::vector<std::function<ExpertWeights(int32_t)>> loaders;
  StackBundle bundle;
  uint64_t owner = 1;
  for (const auto& spec : j.at("layers")) {
    auto mixer = build_mixer_layer(spec.at("mixer"), owner++);
    auto moe = build_moe_layer(spec.at("moe"), max_chunk);
    layers.push_back(std::make_unique<CompleteDecoderLayer>(std::move(mixer), std::move(moe), hidden));
    auto bank = build_expert_bank(spec.at("moe"));
    loaders.push_back(bank->loader());
    bundle.banks.push_back(std::move(bank));
  }
  bundle.stack = std::make_unique<CompleteDecoderStack>(std::move(layers), std::move(loaders),
                                                        hidden, max_chunk);
  return bundle;
}

json run_ops(CompleteDecoderStack& stack, const json& ops, bool trace) {
  json out = json::array();
  for (const auto& op : ops) {
    std::string kind = op.at("op");
    try {
      if (kind == "reset") {
        stack.reset();
        out.push_back({{"op", "reset"}, {"length", stack.length()}});
        continue;
      }
      auto start = std::chrono::steady_clock::now();
      CompleteStackTrace t = kind == "prefill" ? stack.prefill(vec(op, "x"), trace)
                                               : stack.decode(vec(op, "x"), trace);
      double elapsed_ms =
          std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - start)
              .count();
      json record = {{"op", kind}, {"length", stack.length()}, {"output", t.output},
                     {"elapsed_ms", elapsed_ms}};
      if (trace) record["layer_outputs"] = t.layer_outputs;
      out.push_back(record);
    } catch (const std::exception& error) {
      out.push_back({{"op", kind}, {"error", error.what()}, {"length", stack.length()}});
    }
  }
  return out;
}
}  // namespace

int main() {
  try {
    json j;
    std::cin >> j;

    if (j.value("isolation", false)) {
      StackBundle a = build_stack(j.at("stack_a"));
      StackBundle b = build_stack(j.at("stack_b"));
      json steps = json::array();
      for (const auto& step : j.at("steps")) {
        std::string target = step.at("target");
        std::string kind = step.at("op");
        CompleteDecoderStack& stack = target == "a" ? *a.stack : *b.stack;
        try {
          if (kind == "reset") {
            stack.reset();
            steps.push_back({{"target", target}, {"op", "reset"}, {"length", stack.length()}});
            continue;
          }
          CompleteStackTrace t = kind == "prefill" ? stack.prefill(vec(step, "x"), false)
                                                   : stack.decode(vec(step, "x"), false);
          steps.push_back({{"target", target}, {"op", kind}, {"length", stack.length()},
                           {"output", t.output}});
        } catch (const std::exception& error) {
          steps.push_back({{"target", target}, {"op", kind}, {"error", error.what()}});
        }
      }
      std::cout << json({{"steps", steps}}).dump() << '\n';
      return 0;
    }

    size_t free_before = 0, total = 0;
    cudaMemGetInfo(&free_before, &total);
    StackBundle bundle = build_stack(j);
    size_t free_after_build = 0;
    cudaMemGetInfo(&free_after_build, &total);
    bool trace = j.value("trace", false);
    json ops = run_ops(*bundle.stack, j.at("ops"), trace);
    size_t free_after_ops = 0;
    cudaMemGetInfo(&free_after_ops, &total);

    json kinds = json::array();
    for (size_t i = 0; i < bundle.stack->layer_count(); ++i)
      kinds.push_back(kind_name(bundle.stack->kind(i)));
    std::cout << json({{"ops", ops},
                       {"layer_count", bundle.stack->layer_count()},
                       {"kinds", kinds},
                       {"length", bundle.stack->length()},
                       {"allocated", bundle.stack->allocated_bytes()},
                       {"gpu_total", total},
                       {"gpu_free_before", free_before},
                       {"gpu_free_after_build", free_after_build},
                       {"gpu_free_after_ops", free_after_ops}})
                     .dump()
              << '\n';
    return 0;
  } catch (const std::exception& error) {
    std::cout << json({{"error", error.what()}}).dump() << '\n';
    return 1;
  }
}
