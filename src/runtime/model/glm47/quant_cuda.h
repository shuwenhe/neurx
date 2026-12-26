#pragma once
#include <cuda_runtime.h>
#include <cstddef>
#include <cstdint>
namespace neurx::glm47 {
// Low-level launchers only. Caller must hold appropriate ledger leases over
// every device allocation and prove stream completion before reuse or free.
// Packed GGUF rows and FP32 input/output; no implicit FP16 activation conversion.
void launch_rms_norm_fp32(const float* input,size_t input_bytes,const float* weights,size_t weight_bytes,size_t count,float epsilon,float* output,size_t output_bytes,cudaStream_t stream);
void launch_quant_dequant(uint32_t type,const uint8_t* weights,size_t weight_bytes,size_t elements,float* output,size_t output_bytes,cudaStream_t stream);
void launch_quant_matmul(uint32_t type,const uint8_t* weights,size_t weight_bytes,size_t rows,size_t columns,const float* inputs,size_t batch,size_t input_bytes,float* outputs,size_t output_bytes,cudaStream_t stream);
}
