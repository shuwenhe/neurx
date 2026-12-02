#pragma once
#include "mapped_weight_store.h"
#include <cstdint>
#include <vector>
namespace neurx::runtime::model {
// Converts one bounded BF16 slice for existing FP32 CUDA interfaces. The
// budget covers the returned FP32 payload; temporary I/O uses 8 KiB of stack.
std::vector<float> read_bf16_f32(const TensorSlice& slice, uint64_t output_budget_bytes);
}
