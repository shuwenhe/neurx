#pragma once

#include "hybrid_complete_layer.h"
#include "../../../src/runtime/model/qwen35_checkpoint_binding.h"

namespace neurx::cuda::hybrid {

std::vector<float> read_qwen35_bf16(const runtime::model::TensorSlice& slice);
ExpertWeights read_qwen35_expert(const runtime::model::Qwen35CheckpointBinding& checkpoint,
                                size_t index, int32_t expert);
std::unique_ptr<CompleteDecoderLayer> bind_qwen35_layer(
    const runtime::model::Qwen35CheckpointBinding& checkpoint, size_t index,
    int context, int chunk, uint64_t budget, uint64_t headroom);

}
