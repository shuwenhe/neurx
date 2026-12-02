#include "../../backend/platform/cuda/qwen35_model_session.h"

#include <algorithm>
#include <cmath>
#include <iostream>
#include <fstream>
#include <stdexcept>

int main(int argc, char** argv) {
  try {
    if (argc < 2 || argc > 3) throw std::invalid_argument("expected checkpoint directory");
    using neurx::cuda::hybrid::Qwen35ModelSession;
    bool rejected_budget = false;
    try {
      Qwen35ModelSession rejected(argv[1], 64, 2, 1, 512ULL << 20);
    } catch (const std::runtime_error& error) {
      rejected_budget = std::string(error.what()).find("budget") != std::string::npos;
    }
    if (!rejected_budget) throw std::runtime_error("insufficient GPU budget was accepted");
    Qwen35ModelSession model(argv[1], 64, 2, 12ULL << 30, 512ULL << 20);
    const auto reject = [](auto operation, const char* reason) {
      try {
        operation();
      } catch (const std::logic_error&) {
        return;
      }
      throw std::runtime_error(reason);
    };
    reject([&] { model.decode(42); }, "decode accepted an empty session");
    reject([&] { model.prefill({42, -1}); }, "prefill accepted a negative token");
    reject([&] { model.prefill(std::vector<int32_t>(65, 42)); },
           "prefill accepted an over-capacity prompt");
    if (model.length() != 0) throw std::runtime_error("invalid input advanced model state");
    std::vector<std::vector<float>> trace;
    auto logits = model.prefill({42, 43}, argc == 3 ? &trace : nullptr);
    if (argc == 3) {
      std::ofstream out(argv[2], std::ios::binary);
      for (const auto& layer : trace)
        out.write(reinterpret_cast<const char*>(layer.data()), layer.size() * sizeof(float));
      out.write(reinterpret_cast<const char*>(logits.data()), logits.size() * sizeof(float));
      if (!out) throw std::runtime_error("failed to write native trace");
    }
    if (model.length() != 2 || logits.size() != model.config().vocab_size)
      throw std::runtime_error("wrong prefill shape or model length");
    model.reset();
    model.prefill({42});
    auto incremental = model.decode(43);
    float max_abs = 0;
    for (size_t i = 0; i < logits.size(); ++i) {
      if (!std::isfinite(logits[i]) || !std::isfinite(incremental[i]))
        throw std::runtime_error("nonfinite model logits");
      max_abs = std::max(max_abs, std::abs(logits[i] - incremental[i]));
    }
    if (max_abs > 1e-5f || model.length() != 2)
      throw std::runtime_error("two-token prefill and incremental decode diverge");
    const auto next = model.decode(44);
    model.reset();
    const auto across_chunk = model.prefill({42, 43, 44});
    if (across_chunk != next || model.length() != 3)
      throw std::runtime_error("prefill changed at chunk boundary");
    std::cout << "max_abs=" << max_abs << " tracked_device_bytes=" << model.allocated_bytes() << '\n';
  } catch (const std::exception& error) {
    std::cerr << error.what() << '\n';
    return 1;
  }
}
