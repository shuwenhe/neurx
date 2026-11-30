// Phase B synthetic probe: assemble HybridDecoderStack from per-layer synthetic
// weights (no real checkpoint) and drive prefill/decode/reset. All layer weights
// arrive in the JSON fixture so the Python reference uses identical values. A
// second mode builds two independent stacks to exercise state isolation.
#include "../../backend/platform/cuda/hybrid_attention_cuda.h"
#include "../../backend/platform/cuda/hybrid_decoder_layer.h"
#include "../../backend/platform/cuda/hybrid_decoder_stack.h"
#include "../../backend/platform/cuda/hybrid_deltanet_cuda.h"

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

std::unique_ptr<HybridDecoderLayer> build_layer(const json& j, uint64_t owner) {
  std::string type = j.at("type");
  auto input_ln = vec(j, "input_ln");
  uint64_t budget = j.value("budget", uint64_t(256) << 20);
  uint64_t headroom = j.value("headroom", uint64_t(256) << 20);
  if (type == "full_attention") {
    AttentionConfig c{j.at("hidden"), j.at("qh"),   j.at("kh"),    j.at("dim"), j.at("rotary"),
                      j.at("context"), j.at("chunk"), j.at("theta"), j.at("eps")};
    AttentionWeights w;
    w.qg = vec(j, "qg");
    w.k = vec(j, "k");
    w.v = vec(j, "v");
    w.o = vec(j, "o");
    w.qnorm = vec(j, "qnorm");
    w.knorm = vec(j, "knorm");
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

std::unique_ptr<HybridDecoderStack> build_stack(const json& j) {
  std::vector<std::unique_ptr<HybridDecoderLayer>> layers;
  uint64_t owner = 1;
  for (const auto& spec : j.at("layers")) layers.push_back(build_layer(spec, owner++));
  return std::make_unique<HybridDecoderStack>(std::move(layers), j.at("hidden"), j.at("max_chunk"));
}

json run_ops(HybridDecoderStack& stack, const json& ops, bool trace) {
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
      StackTrace t = kind == "prefill" ? stack.prefill(vec(op, "x"), trace)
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

    // State isolation: two independent stacks, interleaved operations.
    if (j.value("isolation", false)) {
      auto a = build_stack(j.at("stack_a"));
      auto b = build_stack(j.at("stack_b"));
      json steps = json::array();
      for (const auto& step : j.at("steps")) {
        std::string target = step.at("target");
        std::string kind = step.at("op");
        HybridDecoderStack& stack = target == "a" ? *a : *b;
        try {
          if (kind == "reset") {
            stack.reset();
            steps.push_back({{"target", target}, {"op", "reset"}, {"length", stack.length()}});
            continue;
          }
          StackTrace t = kind == "prefill" ? stack.prefill(vec(step, "x"), false)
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
    auto stack = build_stack(j);
    size_t free_after_build = 0;
    cudaMemGetInfo(&free_after_build, &total);
    bool trace = j.value("trace", false);
    json ops = run_ops(*stack, j.at("ops"), trace);
    size_t free_after_ops = 0;
    cudaMemGetInfo(&free_after_ops, &total);

    json kinds = json::array();
    for (size_t i = 0; i < stack->layer_count(); ++i) kinds.push_back(kind_name(stack->kind(i)));
    std::cout << json({{"ops", ops},
                       {"layer_count", stack->layer_count()},
                       {"kinds", kinds},
                       {"length", stack->length()},
                       {"allocated", stack->allocated_bytes()},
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
