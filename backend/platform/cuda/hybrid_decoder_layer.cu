#include "hybrid_decoder_layer.h"
#include <cuda_bf16.h>

#include <cuda_runtime.h>

#include <cmath>
#include <mutex>
#include <stdexcept>
#include <variant>

#include "hf_decoder_kernels.cuh"  // neurx::cuda::kernels::rms_norm, add_in_place, blocks
#include "hybrid_mixer_state.h"    // MixerState unified DeltaNet/FullAttention dispatch

namespace neurx::cuda::hybrid {
namespace {
void check(cudaError_t error) {
  if (error != cudaSuccess) throw std::runtime_error(cudaGetErrorString(error));
}
void finite(const std::vector<float>& values) {
  for (float value : values)
    if (!std::isfinite(value)) throw std::invalid_argument("nonfinite tensor");
}
const std::vector<float>& mixer_output(const MixerTrace& trace) {
  return std::visit([](const auto& inner) -> const std::vector<float>& { return inner.output; },
                    trace);
}
}  // namespace

struct HybridDecoderLayer::Impl {
  MixerState mixer;
  uint64_t owner;
  int hidden;
  int max_rows;
  float epsilon;
  bool bf16;
  int device = 0;
  uint64_t used = 0;
  std::mutex mutex;
  float* weight = nullptr;
  float* x = nullptr;
  float* normed = nullptr;
  float* out = nullptr;

  Impl(MixerState mixer_state, const std::vector<float>& layernorm, int hidden_size,
       int rows, double eps, uint64_t owner_id, bool round_bf16 = false)
      : mixer(std::move(mixer_state)),
        owner(owner_id),
        hidden(hidden_size),
        max_rows(rows),
        epsilon(float(eps)), bf16(round_bf16) {
    if (hidden <= 0 || max_rows <= 0) throw std::invalid_argument("invalid layer dimensions");
    if (!owner) throw std::invalid_argument("layer owner must be nonzero");
    if (!std::isfinite(epsilon) || epsilon <= 0.0F)
      throw std::invalid_argument("invalid layer epsilon");
    if (layernorm.size() != size_t(hidden))
      throw std::invalid_argument("input_layernorm shape mismatch");
    finite(layernorm);
    check(cudaGetDevice(&device));
    try {
      weight = allocate(hidden);
      x = allocate(uint64_t(max_rows) * hidden);
      normed = allocate(uint64_t(max_rows) * hidden);
      out = allocate(uint64_t(max_rows) * hidden);
      check(cudaMemcpy(weight, layernorm.data(), hidden * sizeof(float), cudaMemcpyHostToDevice));
    } catch (...) {
      for (float* pointer : {weight, x, normed, out}) cudaFree(pointer);
      throw;
    }
  }
  ~Impl() {
    int previous = 0;
    cudaGetDevice(&previous);
    cudaSetDevice(device);
    for (float* pointer : {weight, x, normed, out}) cudaFree(pointer);
    cudaSetDevice(previous);
  }
  float* allocate(uint64_t count) {
    float* pointer = nullptr;
    check(cudaMalloc(&pointer, count * sizeof(float)));
    used += count * sizeof(float);
    return pointer;
  }
  void same_device() {
    int current = 0;
    check(cudaGetDevice(&current));
    if (current != device) throw std::runtime_error("layer device mismatch");
  }
};

HybridDecoderLayer::HybridDecoderLayer(std::unique_ptr<FullAttentionSession> mixer,
                                       const std::vector<float>& input_layernorm, int hidden,
                                       int max_rows, double epsilon, uint64_t owner, bool bf16)
    : impl_(std::make_unique<Impl>(MixerState(std::move(mixer), owner), input_layernorm, hidden,
                                   max_rows, epsilon, owner, bf16)) {}

HybridDecoderLayer::HybridDecoderLayer(std::unique_ptr<DeltaNetSession> mixer,
                                       const std::vector<float>& input_layernorm, int hidden,
                                       int max_rows, double epsilon, uint64_t owner)
    : impl_(std::make_unique<Impl>(MixerState(std::move(mixer), owner), input_layernorm, hidden,
                                   max_rows, epsilon, owner)) {}

HybridDecoderLayer::HybridDecoderLayer(std::unique_ptr<DeltaNetBF16Session> mixer,
                                       const std::vector<float>& input_layernorm, int hidden,
                                       int max_rows, double epsilon, uint64_t owner)
    : impl_(std::make_unique<Impl>(MixerState(std::move(mixer), owner), input_layernorm, hidden,
                                   max_rows, epsilon, owner, true)) {}

HybridDecoderLayer::~HybridDecoderLayer() = default;

neurx::runtime::model::MixerKind HybridDecoderLayer::kind() const {
  return impl_->mixer.kind(impl_->owner);
}
int HybridDecoderLayer::length() const {
  std::lock_guard<std::mutex> lock(impl_->mutex);
  return impl_->mixer.length(impl_->owner);
}
void HybridDecoderLayer::reset() {
  std::lock_guard<std::mutex> lock(impl_->mutex);
  impl_->mixer.reset(impl_->owner);
}
uint64_t HybridDecoderLayer::allocated_bytes() const {
  return impl_->used + impl_->mixer.allocated_bytes(impl_->owner);
}

DecoderLayerTrace HybridDecoderLayer::forward(const std::vector<float>& input, int position,
                                              bool trace, const Qwen35MropePositions* positions) {
  auto& s = *impl_;
  std::lock_guard<std::mutex> lock(s.mutex);
  s.same_device();
  if (input.empty() || input.size() % s.hidden) throw std::invalid_argument("input shape mismatch");
  int rows = int(input.size() / s.hidden);
  if (rows > s.max_rows) throw std::invalid_argument("row count exceeds layer capacity");
  finite(input);

  // residual path keeps the raw input on device; RMSNorm feeds the mixer.
  check(cudaMemcpy(s.x, input.data(), input.size() * sizeof(float), cudaMemcpyHostToDevice));
  neurx::cuda::kernels::rms_norm<<<neurx::cuda::kernels::blocks(rows), 256>>>(
      s.x, s.weight, s.normed, rows, s.hidden, s.epsilon);
  check(cudaGetLastError());
  check(cudaDeviceSynchronize());

  std::vector<float> normed(input.size());
  check(cudaMemcpy(normed.data(), s.normed, input.size() * sizeof(float), cudaMemcpyDeviceToHost));
  if (s.bf16) for (float& v : normed) v = __bfloat162float(__float2bfloat16_rn(v));
  finite(normed);

  // Unified dispatch: the same call drives DeltaNet or Full Attention.
  MixerTrace mixed = s.mixer.forward(normed, position, s.owner, trace, positions);
  const std::vector<float>& mixer = mixer_output(mixed);
  if (mixer.size() != input.size()) throw std::runtime_error("mixer output shape mismatch");

  check(cudaMemcpy(s.out, mixer.data(), input.size() * sizeof(float), cudaMemcpyHostToDevice));
  neurx::cuda::kernels::add_in_place<<<neurx::cuda::kernels::blocks(rows * s.hidden), 256>>>(
      s.out, s.x, rows * s.hidden);
  check(cudaGetLastError());
  check(cudaDeviceSynchronize());

  DecoderLayerTrace result;
  result.output.resize(input.size());
  check(cudaMemcpy(result.output.data(), s.out, input.size() * sizeof(float),
                   cudaMemcpyDeviceToHost));
  if (s.bf16) for (float& v : result.output) v = __bfloat162float(__float2bfloat16_rn(v));
  finite(result.output);
  if (trace) {
    result.normed = std::move(normed);
    result.mixer = mixer;
  }
  return result;
}
}  // namespace neurx::cuda::hybrid
