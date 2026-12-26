#pragma once
#include <cuda_runtime.h>
#include <cstddef>
#include <cstdint>
namespace neurx::glm47 {
// Fixed 2048-wide component glue. The caller must own ledger leases for every
// buffer and ensure each contains at least 2048 floats until event completion.
// Layer-0 dense FFN, fixed GLM-4.7 Flash dimensions and GGUF types.
// Caller holds ledger leases for all buffers through stream completion.
void launch_dense_ffn(const uint8_t* gate,size_t gate_bytes,const uint8_t* up,size_t up_bytes,const uint8_t* down,size_t down_bytes,const float* input,size_t input_bytes,float* workspace,size_t workspace_bytes,float* output,size_t output_bytes,cudaStream_t stream);
void launch_layer_ffn_input(const float* input,const float* attention,const float* norm,float* residual,float* normalized,cudaStream_t stream);
void launch_layer_residual(const float* residual,const float* feed_forward,float* output,cudaStream_t stream);
}
