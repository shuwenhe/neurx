#pragma once
#include <cuda_runtime.h>
#include <cstddef>
#include <cstdint>
namespace neurx::glm47 {
// Synchronous-test component launchers; caller owns ledger transactions,
// validates checkpoint metadata, transfers only the selected experts in GPU
// router order, and proves completion before reuse or freeing any storage.
size_t moe_workspace_bytes();size_t moe_input_offset();size_t moe_logits_offset();size_t moe_ids_offset();size_t moe_weights_offset();size_t moe_output_offset();
void launch_moe_router_component(const uint8_t* router_and_bias,size_t weight_bytes,float* workspace,size_t workspace_bytes,cudaStream_t stream);
void launch_moe_single_expert_typed(const uint8_t* expert,size_t weight_bytes,uint32_t down_type,float* workspace,size_t workspace_bytes,size_t index,cudaStream_t stream);
void launch_moe_single_expert_component(const uint8_t* expert,size_t weight_bytes,float* workspace,size_t workspace_bytes,size_t index,cudaStream_t stream);
void launch_moe_aggregate_component(float* workspace,size_t workspace_bytes,cudaStream_t stream);
void launch_moe_experts_component(const uint8_t* selected_and_shared,size_t weight_bytes,float* workspace,size_t workspace_bytes,cudaStream_t stream);
}
