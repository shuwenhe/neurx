#include "qwen35_vision_mlp.h"
#include "qwen35_vision_observer.h"
#include "qwen35_vision_patch.h"
#include <cuda_bf16.h>
#include <cuda_runtime.h>
#include <climits>
#include <cmath>
#include <stdexcept>
namespace neurx::cuda::hybrid {
namespace {
void check(cudaError_t e){if(e!=cudaSuccess)throw std::runtime_error(cudaGetErrorString(e));}
__global__ void gelu(float* values,int n) {
  const int i=blockIdx.x*blockDim.x+threadIdx.x;if(i>=n)return;
  const float x=values[i];
  const float y=0.5f*x*(1.0f+tanhf(0.7978845608028654f*(x+0.044715f*x*x*x)));
  values[i]=__bfloat162float(__float2bfloat16_rn(y));
}
}
std::vector<float> qwen35_vision_mlp(const std::vector<float>& input,
    const std::vector<float>& w1,const std::vector<float>& b1,
    const std::vector<float>& w2,const std::vector<float>& b2,int hidden,int intermediate) {
  std::vector<float> result; { VisionObserverScope scope(vision_observer_layer,"fc1");result=qwen35_vision_patch_embed(input,w1,b1,hidden,intermediate); }
  if(result.size()>size_t(INT_MAX))throw std::invalid_argument("vision MLP exceeds CUDA index limit");
  float* dev=nullptr;check(cudaMalloc(&dev,result.size()*sizeof(float)));
  try {
    check(cudaMemcpy(dev,result.data(),result.size()*sizeof(float),cudaMemcpyHostToDevice));
    gelu<<<(result.size()+255)/256,256>>>(dev,int(result.size()));check(cudaGetLastError());
    check(cudaMemcpy(result.data(),dev,result.size()*sizeof(float),cudaMemcpyDeviceToHost));
    check(cudaFree(dev));dev=nullptr;
  } catch (...) {if(dev)cudaFree(dev);throw;}
  { VisionObserverScope scope(vision_observer_layer,"fc2");return qwen35_vision_patch_embed(result,w2,b2,intermediate,hidden); }
}
}
