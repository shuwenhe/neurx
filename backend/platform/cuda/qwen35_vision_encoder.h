#pragma once
#include "../../../src/runtime/model/qwen35_vision_binding.h"
#include <functional>
#include <string>
#include <vector>
namespace neurx::cuda::hybrid {
// Streaming checkpoint weights; the input is a single image's normalized
// flattened patches in spatial-merge order and the output is merged embeddings.
class Qwen35VisionEncoder {
 public:
  explicit Qwen35VisionEncoder(const std::string& directory);
  const neurx::runtime::model::Qwen35VisionConfig& config() const;
  std::vector<float> encode(const std::vector<float>& pixels,int grid_height,int grid_width,
      const std::function<void(size_t,const std::vector<float>&)>& trace = {}) const;
 private:
  neurx::runtime::model::Qwen35VisionBinding model_;
};
}
