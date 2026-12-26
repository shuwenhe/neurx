#pragma once
#include <cuda_runtime.h>
#include <cstddef>
#include <cstdint>
#include <vector>
namespace neurx::glm47 {
// Isolated fixed-shape GLM-4.7 component. Caller owns checkpoint validation,
// device buffer ledger transactions, stream completion, position sequencing,
// and quarantines workspace on failure. Not a production inference interface.
size_t mla_attention_workspace_bytes(size_t capacity);
size_t mla_workspace_input_offset(size_t capacity);
size_t mla_workspace_qa_offset(size_t capacity);
size_t mla_workspace_qnorm_offset(size_t capacity);
size_t mla_workspace_kv_offset(size_t capacity);
size_t mla_workspace_absorbed_offset(size_t capacity);
size_t mla_workspace_weighted_offset(size_t capacity);
size_t mla_workspace_values_offset(size_t capacity);
size_t mla_workspace_query_offset(size_t capacity);
size_t mla_workspace_latent_offset(size_t capacity);
size_t mla_workspace_key_offset(size_t capacity);
size_t mla_workspace_scores_offset(size_t capacity);
size_t mla_workspace_prob_offset(size_t capacity);
size_t mla_workspace_output_offset(size_t capacity);
size_t mla_workspace_residual_offset(size_t capacity);
void launch_mla_attention_component(const uint8_t* weights,size_t weight_bytes,const std::vector<size_t>& offsets,float* workspace,size_t workspace_bytes,size_t capacity,size_t position,cudaStream_t stream);
}
