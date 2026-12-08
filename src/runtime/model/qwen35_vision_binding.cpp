#include "qwen35_vision_binding.h"
#include "strict_model_json.h"
#include <cmath>
#include <map>
#include <stdexcept>
#include <utility>

namespace neurx::runtime::model {
namespace {
using Shape = std::vector<uint64_t>;
using detail::checked_mul;
using detail::model_json;
constexpr const char* prefix = "model.visual.";

uint64_t dimension(const model_json& j, const char* name) {
  auto n = detail::natural(j.at(name));
  if (n == 0 || n > 1048576) throw std::runtime_error(std::string("invalid vision dimension: ") + name);
  return n;
}
Qwen35VisionConfig parse(const std::string& directory) {
  auto root = detail::strict_parse(detail::read_small_file(directory + "/config.json"));
  if (root.at("model_type") != "qwen3_5_moe") throw std::runtime_error("unsupported vision model type");
  const auto& j = root.at("vision_config");
  if (j.at("model_type") != "qwen3_5_moe" || j.at("hidden_act") != "gelu_pytorch_tanh" ||
      !j.at("deepstack_visual_indexes").is_array() || !j.at("deepstack_visual_indexes").empty())
    throw std::runtime_error("unsupported vision architecture");
  Qwen35VisionConfig c{dimension(j,"depth"), dimension(j,"hidden_size"), dimension(j,"intermediate_size"),
      dimension(j,"num_heads"), dimension(j,"in_channels"), dimension(j,"out_hidden_size"),
      dimension(j,"patch_size"), dimension(j,"spatial_merge_size"), dimension(j,"temporal_patch_size"),
      dimension(j,"num_position_embeddings")};
  if (c.depth > 4096 || c.hidden_size % c.num_heads != 0)
    throw std::runtime_error("invalid vision depth or attention heads");
  auto side = uint64_t(std::sqrt(double(c.num_position_embeddings)));
  if (side * side != c.num_position_embeddings) throw std::runtime_error("vision position grid must be square");
  return c;
}
std::map<std::string,Shape> requirements(const Qwen35VisionConfig& c) {
  std::map<std::string,Shape> r;
  const uint64_t h = c.hidden_size, m = c.intermediate_size;
  const auto merged = checked_mul(h, checked_mul(c.spatial_merge_size, c.spatial_merge_size));
  r["patch_embed.proj.weight"] = {h,c.in_channels,c.temporal_patch_size,c.patch_size,c.patch_size};
  r["patch_embed.proj.bias"] = {h};
  r["pos_embed.weight"] = {c.num_position_embeddings,h};
  r["merger.norm.weight"] = {h}; r["merger.norm.bias"] = {h};
  r["merger.linear_fc1.weight"] = {merged,merged}; r["merger.linear_fc1.bias"] = {merged};
  r["merger.linear_fc2.weight"] = {c.out_hidden_size,merged}; r["merger.linear_fc2.bias"] = {c.out_hidden_size};
  for (uint64_t i=0; i<c.depth; ++i) {
    const auto p = "blocks." + std::to_string(i) + ".";
    for (const auto* name : {"norm1", "norm2"}) {
      r[p+name+".weight"]={h}; r[p+name+".bias"]={h};
    }
    const auto linear = [&](const char* name, uint64_t out, uint64_t in) {
      r[p+name+".weight"]={out,in}; r[p+name+".bias"]={out};
    };
    linear("attn.qkv",checked_mul(3,h),h); linear("attn.proj",h,h);
    linear("mlp.linear_fc1",m,h); linear("mlp.linear_fc2",h,m);
  }
  return r;
}
}
Qwen35VisionBinding::Qwen35VisionBinding(Qwen35VisionConfig config, MappedWeightStore store, uint64_t count)
  : config_(config), store_(std::move(store)), tensor_count_(count) {}
Qwen35VisionBinding Qwen35VisionBinding::open(const std::string& directory) {
  auto config = parse(directory);
  auto expected = requirements(config);
  auto store = MappedWeightStore::open(directory);
  for (const auto& item : expected) {
    const auto& actual = store.view(std::string(prefix) + item.first);
    if (actual.dtype != "BF16" || actual.shape != item.second)
      throw std::runtime_error("visual tensor shape/dtype mismatch: " + item.first);
  }
  for (const auto& item : store.tensors()) {
    if (item.first.rfind(prefix,0) == 0 && !expected.count(item.first.substr(std::char_traits<char>::length(prefix))))
      throw std::runtime_error("unexpected visual tensor: " + item.first);
  }
  return Qwen35VisionBinding(config,std::move(store),expected.size());
}
TensorSlice Qwen35VisionBinding::tensor(const std::string& relative_name) const {
  return store_.tensor(std::string(prefix) + relative_name);
}
}
