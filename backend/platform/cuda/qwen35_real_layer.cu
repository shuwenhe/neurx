#include "qwen35_real_layer.h"

#include "../../../src/runtime/model/qwen35_weight_reader.h"
#include <limits>
#include <stdexcept>

namespace neurx::cuda::hybrid {
namespace {

void check_wrapper_headroom(uint64_t bytes, uint64_t headroom) {
  size_t available, total;
  const auto status = cudaMemGetInfo(&available, &total);
  if (status != cudaSuccess) throw std::runtime_error(cudaGetErrorString(status));
  if (headroom > available || bytes > available - headroom)
    throw std::runtime_error("Qwen layer wrapper memory admission rejected");
}

int dimension(uint64_t value) {
  if (!value || value > std::numeric_limits<int>::max())
    throw std::invalid_argument("Qwen dimension outside CUDA session range");
  return static_cast<int>(value);
}

}

std::vector<float> read_qwen35_bf16(const runtime::model::TensorSlice& slice) {
  if (slice.size() > std::numeric_limits<uint64_t>::max() / 2)
    throw std::invalid_argument("Qwen BF16 slice size overflow");
  return runtime::model::read_bf16_f32(slice, slice.size() * 2);
}

ExpertWeights read_qwen35_expert(const runtime::model::Qwen35CheckpointBinding& checkpoint,
                                size_t index, int32_t expert) {
  const auto weights = checkpoint.expert(index, expert);
  if (weights.gate_up.dtype() != "BF16" || weights.down.dtype() != "BF16")
    throw std::invalid_argument("Qwen expert loader requires BF16 checkpoint weights");
  ExpertWeights result;
  result.gate_up_bits.resize(weights.gate_up.size() / sizeof(uint16_t));
  result.down_bits.resize(weights.down.size() / sizeof(uint16_t));
  weights.gate_up.copy(0, result.gate_up_bits.data(), weights.gate_up.size());
  weights.down.copy(0, result.down_bits.data(), weights.down.size());
  return result;
}

std::unique_ptr<CompleteDecoderLayer> bind_qwen35_layer(
    const runtime::model::Qwen35CheckpointBinding& checkpoint, size_t index,
    int context, int chunk, uint64_t budget, uint64_t headroom) {
  const auto& c = checkpoint.config();
  if (context <= 0 || uint64_t(context) > c.max_positions || chunk <= 0 || chunk > context)
    throw std::invalid_argument("invalid Qwen session context or chunk");
  const auto layer = checkpoint.layer(index);
  const auto weight = [&](const char* name) { return read_qwen35_bf16(layer.weights.at(name)); };
  const int hidden = dimension(c.hidden_size);
  const uint64_t wrapper_bytes = sizeof(float) * uint64_t(hidden) * (1 + 3ULL * chunk);
  if (wrapper_bytes > budget / 2 ||
      headroom > std::numeric_limits<uint64_t>::max() - wrapper_bytes)
    throw std::runtime_error("Qwen layer budget exhausted before mixer binding");
  // The shared layer kernels accept multiplicative scales. Qwen stores
  // zero-centered RMSNorm parameters for the pre- and post-mixer norms.
  const auto norm_scale = [&](const char* name) {
    auto scale = weight(name);
    for (float& value : scale) value += 1.0f;
    return scale;
  };
  const auto input_norm = norm_scale("input_layernorm.weight");
  std::unique_ptr<HybridDecoderLayer> mixer;
  if (layer.kind == runtime::model::MixerKind::full_attention) {
    const auto& a = c.full;
    const AttentionConfig config{hidden, dimension(a.query_heads), dimension(a.kv_heads),
                                 dimension(a.head_dim), dimension(a.rotary_dim), context, chunk,
                                 a.theta, c.rms_epsilon, true, int(a.mrope_section.at(1)), int(a.mrope_section.at(2))};
    const AttentionWeights weights{weight("self_attn.q_proj.weight"), weight("self_attn.k_proj.weight"),
                                   weight("self_attn.v_proj.weight"), weight("self_attn.o_proj.weight"),
                                   weight("self_attn.q_norm.weight"), weight("self_attn.k_norm.weight")};
    auto session = std::make_unique<FullAttentionSession>(config, weights, budget - 2 * wrapper_bytes, headroom + wrapper_bytes);
    check_wrapper_headroom(wrapper_bytes, headroom);
    mixer = std::make_unique<HybridDecoderLayer>(std::move(session), input_norm, hidden, chunk,
                                                 c.rms_epsilon, index + 1, true);
  } else {
    const auto& d = c.delta;
    const DeltaConfig config{hidden, dimension(d.key_heads), dimension(d.value_heads),
                             dimension(d.key_dim), dimension(d.value_dim), dimension(d.conv_kernel),
                             context, chunk, c.rms_epsilon};
    const DeltaWeights weights{weight("linear_attn.in_proj_qkv.weight"), weight("linear_attn.in_proj_z.weight"),
                               weight("linear_attn.in_proj_a.weight"), weight("linear_attn.in_proj_b.weight"),
                               weight("linear_attn.conv1d.weight"), weight("linear_attn.A_log"),
                               weight("linear_attn.dt_bias"), weight("linear_attn.norm.weight"),
                               weight("linear_attn.out_proj.weight")};
    auto session = std::make_unique<DeltaNetBF16Session>(config, weights, budget - 2 * wrapper_bytes, headroom + wrapper_bytes);
    check_wrapper_headroom(wrapper_bytes, headroom);
    mixer = std::make_unique<HybridDecoderLayer>(std::move(session), input_norm, hidden, chunk,
                                                 c.rms_epsilon, index + 1);
  }
  if (mixer->allocated_bytes() >= budget - wrapper_bytes) throw std::runtime_error("Qwen layer budget exhausted");
  const MoEConfig moe_config{hidden, dimension(c.moe.experts), dimension(c.moe.top_k),
                             dimension(c.moe.intermediate), dimension(c.moe.shared_intermediate), true, chunk, true};
  const MoEWeights moe_weights{weight("mlp.gate.weight"), weight("mlp.shared_expert_gate.weight"),
                               weight("mlp.shared_expert.gate_proj.weight"), weight("mlp.shared_expert.up_proj.weight"),
                               weight("mlp.shared_expert.down_proj.weight")};
  auto session = std::make_unique<MoESession>(moe_config, moe_weights,
                                              budget - mixer->allocated_bytes() - wrapper_bytes, headroom + wrapper_bytes);
  check_wrapper_headroom(wrapper_bytes, headroom);
  auto moe = std::make_unique<MoEDecoderLayer>(std::move(session), norm_scale("post_attention_layernorm.weight"),
                                               hidden, chunk, c.rms_epsilon, true);
  auto result = std::make_unique<CompleteDecoderLayer>(std::move(mixer), std::move(moe), hidden);
  if (result->allocated_bytes() > budget) throw std::runtime_error("Qwen layer budget exceeded");
  return result;
}

}
