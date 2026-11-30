#pragma once
#include <cuda_runtime.h>

// Internal-linkage post-attention RMSNorm + residual-add used by the MoE and
// complete decoder half-layers. The anonymous namespace gives these kernels
// internal linkage so this header can be included alongside the external-linkage
// kernels in hf_decoder_kernels.cuh (used by the Phase A mixer half) without a
// multi-translation-unit ODR clash. The RMSNorm math is identical to
// neurx::cuda::kernels::rms_norm (sequential square sum, rsqrtf), so numerics
// match the Phase A reference exactly.
namespace neurx::cuda::hybrid::layer_ops {
namespace {
inline int blocks(int count) { return (count + 255) / 256; }

__global__ void rms_norm(const float* input, const float* weight, float* output, int rows,
                         int hidden, float epsilon) {
  const int row = blockIdx.x * blockDim.x + threadIdx.x;
  if (row >= rows) return;
  float square_sum = 0.0F;
  for (int column = 0; column < hidden; ++column) {
    const float value = input[static_cast<long long>(row) * hidden + column];
    square_sum += value * value;
  }
  const float inverse = rsqrtf(square_sum / hidden + epsilon);
  for (int column = 0; column < hidden; ++column) {
    const long long index = static_cast<long long>(row) * hidden + column;
    output[index] = input[index] * inverse * weight[column];
  }
}

__global__ void add_in_place(float* target, const float* value, int count) {
  const int index = blockIdx.x * blockDim.x + threadIdx.x;
  if (index < count) target[index] += value[index];
}
}  // namespace
}  // namespace neurx::cuda::hybrid::layer_ops
