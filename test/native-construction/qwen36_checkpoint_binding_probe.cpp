#include "../../src/runtime/model/qwen35_checkpoint_binding.h"
#include "../../src/runtime/model/qwen35_weight_reader.h"
#include <iostream>
#include <stdexcept>
using namespace neurx::runtime::model;
int main(int argc, char** argv) {
  try {
    if (argc != 2 && argc != 3) return 2;
    TensorSlice retained;
    {
      auto binding = Qwen35CheckpointBinding::open(argv[1]);
      const auto& config = binding.config();
      size_t linear = 0, full = 0, count = 0;
      for (size_t i = 0; i < config.layer_types.size(); ++i) {
        auto layer = binding.layer(i);
        if (layer.kind == MixerKind::linear_attention) ++linear; else ++full;
        count += layer.weights.size();
        if (layer.weights.count("mlp.experts.gate_up_proj") != 1 ||
            layer.weights.count("mlp.experts.down_proj") != 1) throw std::runtime_error("missing expert binding");
        auto expert = binding.expert(i, 0);
        if (expert.gate_up.size() == 0 || expert.down.size() == 0) throw std::runtime_error("empty expert");
      }
      retained = binding.embedding_row(0);
      if (retained.size() != config.hidden_size * 2) throw std::runtime_error("bad embedding row size");
      auto floats = read_bf16_f32(retained, retained.size() * 2);
      if (floats.size() != config.hidden_size) throw std::runtime_error("bad conversion size");
      if (argc == 3 && floats[0] != 1.0f) throw std::runtime_error("incorrect BF16 conversion");
      bool limit_rejected = false;
      try { read_bf16_f32(retained, retained.size() * 2 - 1); } catch (const std::length_error&) { limit_rejected = true; }
      if (!limit_rejected) throw std::runtime_error("conversion budget ignored");
      bool rejected = false;
      try { binding.layer(config.layer_types.size()); } catch (const std::out_of_range&) { rejected = true; }
      if (!rejected) throw std::runtime_error("invalid layer accepted");
      rejected = false;
      try { binding.expert(0, config.moe.experts); } catch (const std::out_of_range&) { rejected = true; }
      if (!rejected) throw std::runtime_error("invalid expert accepted");
      std::cout << config.layer_types.size() << ' ' << linear << ' ' << full << ' ' << count << ' ' << binding.text_tensor_count() << '\n';
    }
    unsigned char bytes[2]; retained.copy(0, bytes, 2);
    std::cout << "retained " << static_cast<int>(bytes[0]) << ' ' << static_cast<int>(bytes[1]) << '\n';
  } catch (const std::exception& e) { std::cerr << e.what() << '\n'; return 1; }
}
