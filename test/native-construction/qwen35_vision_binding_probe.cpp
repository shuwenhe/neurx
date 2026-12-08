#include "../../src/runtime/model/qwen35_vision_binding.h"
#include <iostream>
#include <nlohmann/json.hpp>
int main(int argc, char** argv) {
  try {
    if (argc != 2) throw std::runtime_error("expected checkpoint directory");
    auto v = neurx::runtime::model::Qwen35VisionBinding::open(argv[1]);
    auto s = v.tensor("patch_embed.proj.weight");
    std::cout << nlohmann::json{{"tensors",v.tensor_count()}, {"depth",v.config().depth},
      {"shape",s.shape()}, {"dtype",s.dtype()}}.dump() << '\n';
    return 0;
  } catch (const std::exception& e) { std::cerr << e.what() << '\n'; return 1; }
}
