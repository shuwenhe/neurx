#include "layer_cuda_component.h"
#include "quant_cuda.h"
#include <stdexcept>
#include <cmath>
namespace neurx::glm47 {
namespace {
__global__ void add(const float* a,const float* b,float* out){unsigned i=blockIdx.x*blockDim.x+threadIdx.x;if(i<2048)out[i]=a[i]+b[i];}
__global__ void gated_activation(float* gate,const float* up){unsigned i=blockIdx.x*blockDim.x+threadIdx.x;if(i<10240){float v=gate[i];gate[i]=(v>=0?v/(1+expf(-v)):v*expf(v)/(1+expf(v)))*up[i];}}
void check(cudaError_t e){if(e!=cudaSuccess)throw std::runtime_error(cudaGetErrorString(e));}
}
void launch_dense_ffn(const uint8_t* gate,size_t gate_bytes,const uint8_t* up,size_t up_bytes,const uint8_t* down,size_t down_bytes,const float* input,size_t input_bytes,float* workspace,size_t workspace_bytes,float* output,size_t output_bytes,cudaStream_t s){
 constexpr size_t input_n=2048,mid=10240; if(!gate||!up||!down||!input||!workspace||!output||input_bytes<input_n*sizeof(float)||workspace_bytes<2*mid*sizeof(float)||output_bytes<input_n*sizeof(float))throw std::invalid_argument("invalid dense FFN buffers");
 launch_quant_matmul(12,gate,gate_bytes,mid,input_n,input,1,input_bytes,workspace,mid*sizeof(float),s);
 launch_quant_matmul(12,up,up_bytes,mid,input_n,input,1,input_bytes,workspace+mid,mid*sizeof(float),s);
 gated_activation<<<80,128,0,s>>>(workspace,workspace+mid);check(cudaGetLastError());
 launch_quant_matmul(14,down,down_bytes,input_n,mid,workspace,1,mid*sizeof(float),output,output_bytes,s);
}
void launch_layer_ffn_input(const float* x,const float* a,const float* norm,float* residual,float* output,cudaStream_t s){if(!x||!a||!norm||!residual||!output)throw std::invalid_argument("invalid layer buffers");add<<<16,128,0,s>>>(x,a,residual);check(cudaGetLastError());launch_rms_norm_fp32(residual,2048*4,norm,2048*4,2048,1e-5f,output,2048*4,s);}
void launch_layer_residual(const float* residual,const float* ffn,float* out,cudaStream_t s){if(!residual||!ffn||!out)throw std::invalid_argument("invalid residual buffers");add<<<16,128,0,s>>>(residual,ffn,out);check(cudaGetLastError());}
}
