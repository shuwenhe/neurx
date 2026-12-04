#include "hybrid_moe_layer.h"
#include <cuda_bf16.h>

#include <cuda_runtime.h>

#include <cmath>
#include <mutex>
#include <stdexcept>

#include "hybrid_layer_ops.cuh"  // internal-linkage rms_norm, add_in_place, blocks

namespace neurx::cuda::hybrid {
namespace {
void check(cudaError_t error) {
  if (error != cudaSuccess) throw std::runtime_error(cudaGetErrorString(error));
}
void finite(const std::vector<float>& values) {
  for (float value : values)
    if (!std::isfinite(value)) throw std::invalid_argument("nonfinite tensor");
}
}  // namespace

struct MoEDecoderLayer::Impl {
  std::unique_ptr<MoESession> moe;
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

  Impl(std::unique_ptr<MoESession> session, const std::vector<float>& layernorm, int hidden_size,
       int rows, double eps, bool round_bf16)
      : moe(std::move(session)), hidden(hidden_size), max_rows(rows), epsilon(float(eps)), bf16(round_bf16) {
    if (!moe) throw std::invalid_argument("null MoE session");
    if (hidden <= 0 || max_rows <= 0) throw std::invalid_argument("invalid MoE layer dimensions");
    if (!std::isfinite(epsilon) || epsilon <= 0.0F)
      throw std::invalid_argument("invalid MoE layer epsilon");
    if (layernorm.size() != size_t(hidden))
      throw std::invalid_argument("post_attention_layernorm shape mismatch");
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
    if (current != device) throw std::runtime_error("MoE layer device mismatch");
  }
};

MoEDecoderLayer::MoEDecoderLayer(std::unique_ptr<MoESession> moe,
                                 const std::vector<float>& post_attention_ln, int hidden,
                                 int max_rows, double epsilon, bool bf16)
    : impl_(std::make_unique<Impl>(std::move(moe), post_attention_ln, hidden, max_rows, epsilon, bf16)) {}

MoEDecoderLayer::~MoEDecoderLayer() = default;

bool MoEDecoderLayer::try_enable_decode_cache(int entries) {
  return impl_->moe->try_enable_decode_cache(entries);
}
size_t MoEDecoderLayer::decode_cache_slots() const { return impl_->moe->decode_cache_slots(); }

uint64_t MoEDecoderLayer::allocated_bytes() const {
  return impl_->used + impl_->moe->allocated_bytes();
}

MoELayerTrace MoEDecoderLayer::forward(const std::vector<float>& input,
                                       const std::function<ExpertWeights(int32_t)>& expert_loader,
                                       bool trace) {
  auto& s = *impl_;
  std::lock_guard<std::mutex> lock(s.mutex);
  s.same_device();
  if (input.empty() || input.size() % s.hidden) throw std::invalid_argument("input shape mismatch");
  int rows = int(input.size() / s.hidden);
  if (rows > s.max_rows) throw std::invalid_argument("row count exceeds MoE layer capacity");
  finite(input);

  // residual path keeps the raw input on device; RMSNorm feeds the MoE block.
  check(cudaMemcpy(s.x, input.data(), input.size() * sizeof(float), cudaMemcpyHostToDevice));
  layer_ops::rms_norm<<<layer_ops::blocks(rows), 256>>>(s.x, s.weight, s.normed, rows, s.hidden,
                                                        s.epsilon);
  check(cudaGetLastError());
  check(cudaDeviceSynchronize());

  std::vector<float> normed(input.size());
  check(cudaMemcpy(normed.data(), s.normed, input.size() * sizeof(float), cudaMemcpyDeviceToHost));
  if (s.bf16) for (float& v : normed) v = __bfloat162float(__float2bfloat16_rn(v));
  finite(normed);

  MoETrace moe = s.moe->forward(normed, expert_loader, trace);
  if (moe.output.size() != input.size()) throw std::runtime_error("MoE output shape mismatch");

  check(cudaMemcpy(s.out, moe.output.data(), input.size() * sizeof(float), cudaMemcpyHostToDevice));
  layer_ops::add_in_place<<<layer_ops::blocks(rows * s.hidden), 256>>>(s.out, s.x, rows * s.hidden);
  check(cudaGetLastError());
  check(cudaDeviceSynchronize());

  MoELayerTrace result;
  result.output.resize(input.size());
  check(cudaMemcpy(result.output.data(), s.out, input.size() * sizeof(float),
                   cudaMemcpyDeviceToHost));
  if (s.bf16) for (float& v : result.output) v = __bfloat162float(__float2bfloat16_rn(v));
  finite(result.output);
  if (trace) {
    result.normed = std::move(normed);
    result.moe = std::move(moe.output);
  }
  return result;
}
}  // namespace neurx::cuda::hybrid
