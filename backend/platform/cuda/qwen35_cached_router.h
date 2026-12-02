#pragma once
#include "qwen35_weight_session.h"
namespace neurx::cuda::hybrid {
// Input and output remain owned by the caller until stream completion.
void launch_cached_router(const GpuWeightLease& weights, const void* input_bf16,
                          float* output, int tokens, int hidden, int experts, cudaStream_t stream);
}
