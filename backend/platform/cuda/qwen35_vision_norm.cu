#include "qwen35_vision_norm.h"
#include "qwen35_vision_observer.h"
#include <cuda_bf16.h>
#include <cuda_runtime.h>
#include <algorithm>
#include <cmath>
#include <climits>
#include <cstdint>
#include <stdexcept>
#include <vector>
namespace neurx::cuda::hybrid {
namespace {
void check(cudaError_t status) { if(status!=cudaSuccess)throw std::runtime_error(cudaGetErrorString(status)); }
struct Buffer {
  float* data=nullptr;
  explicit Buffer(size_t count) {check(cudaMalloc(&data,count*sizeof(float)));}
  ~Buffer(){if(data)cudaFree(data);}
  Buffer(const Buffer&)=delete;Buffer& operator=(const Buffer&)=delete;
};
__global__ void layer_norm(const float* input,const float* weight,const float* bias,
                           float* output,int rows,int hidden,float epsilon) {
  int row=blockIdx.x*blockDim.x+threadIdx.x;if(row>=rows)return;
  const float* src=input+row*hidden;float mean=0;
  for(int i=0;i<hidden;++i)mean+=src[i];mean/=hidden;
  float variance=0;for(int i=0;i<hidden;++i){float d=src[i]-mean;variance+=d*d;}
  const float inv=rsqrtf(variance/hidden+epsilon);
  for(int i=0;i<hidden;++i)output[row*hidden+i]=__bfloat162float(__float2bfloat16_rn((src[i]-mean)*inv*weight[i]+bias[i]));
}
}
std::vector<float> qwen35_vision_layer_norm(const std::vector<float>& input,
    const std::vector<float>& weight,const std::vector<float>& bias,int hidden,float epsilon) {
  if(hidden<=0 || input.empty() || input.size()%size_t(hidden) ||
     weight.size()!=size_t(hidden) || bias.size()!=size_t(hidden) ||
     !std::isfinite(epsilon) || epsilon<=0 || input.size()>size_t(INT_MAX))
    throw std::invalid_argument("invalid vision layernorm shape or epsilon");
  for(const auto* v:{&input,&weight,&bias})
    if(!std::all_of(v->begin(),v->end(),[](float x){return std::isfinite(x);}))
      throw std::invalid_argument("nonfinite vision layernorm input");
  const auto rows=input.size()/size_t(hidden);
  const uint64_t bytes=(uint64_t(input.size())*2+weight.size()+bias.size())*sizeof(float);
  size_t free=0,total=0;check(cudaMemGetInfo(&free,&total));
  constexpr uint64_t headroom=512ULL<<20;
  if(free<headroom || bytes>free-headroom)throw std::runtime_error("vision layernorm GPU memory admission rejected");
  Buffer in(input.size()),w(weight.size()),b(bias.size()),out(input.size());
  check(cudaMemcpy(in.data,input.data(),input.size()*sizeof(float),cudaMemcpyHostToDevice));
  check(cudaMemcpy(w.data,weight.data(),weight.size()*sizeof(float),cudaMemcpyHostToDevice));
  check(cudaMemcpy(b.data,bias.data(),bias.size()*sizeof(float),cudaMemcpyHostToDevice));
  observe_vision_device("input",in.data,rows,hidden);observe_vision_device("weight",w.data,1,hidden);observe_vision_device("bias",b.data,1,hidden);
  layer_norm<<<(rows+127)/128,128>>>(in.data,w.data,b.data,out.data,int(rows),hidden,epsilon);
  check(cudaGetLastError());observe_vision_device("output",out.data,rows,hidden);std::vector<float> result(input.size());
  check(cudaMemcpy(result.data(),out.data,result.size()*sizeof(float),cudaMemcpyDeviceToHost));
  if(!std::all_of(result.begin(),result.end(),[](float x){return std::isfinite(x);}))
    throw std::runtime_error("nonfinite vision layernorm output");
  return result;
}
}
