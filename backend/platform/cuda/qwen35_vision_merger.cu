#include "qwen35_vision_merger.h"
#include "qwen35_vision_norm.h"
#include "qwen35_vision_patch.h"
#include <cuda_bf16.h>
#include <cuda_runtime.h>
#include <cstdint>
#include <cstring>
#include <limits>
#include <stdexcept>
namespace neurx::cuda::hybrid {
namespace {
void check(cudaError_t e){if(e!=cudaSuccess)throw std::runtime_error(cudaGetErrorString(e));}
std::vector<float> read(const neurx::runtime::model::TensorSlice& s){if(s.dtype()!="BF16"||s.size()%2)throw std::runtime_error("invalid BF16 vision tensor");std::vector<uint16_t> raw(s.size()/2);s.copy(0,raw.data(),s.size());std::vector<float> out(raw.size());for(size_t i=0;i<raw.size();++i){uint32_t bits=uint32_t(raw[i])<<16;std::memcpy(&out[i],&bits,4);}return out;}
__global__ void gelu_exact(float* x,int n){int i=blockIdx.x*blockDim.x+threadIdx.x;if(i>=n)return;float v=x[i];x[i]=__bfloat162float(__float2bfloat16_rn(0.5f*v*(1.0f+erff(v*0.7071067811865476f))));}
}
std::vector<float> qwen35_vision_merger(const neurx::runtime::model::Qwen35VisionBinding& model,const std::vector<float>& input){
 const auto& c=model.config();uint64_t group=c.spatial_merge_size*c.spatial_merge_size;
 if(c.hidden_size>INT32_MAX||c.out_hidden_size>INT32_MAX||group>INT32_MAX/c.hidden_size||input.empty()||input.size()%(group*c.hidden_size))throw std::invalid_argument("invalid vision merger shape");
 int h=int(c.hidden_size),merged=int(group*c.hidden_size),out=int(c.out_hidden_size);
 auto get=[&](const char* name){return read(model.tensor(std::string("merger.")+name));};
 auto normalized=qwen35_vision_layer_norm(input,get("norm.weight"),get("norm.bias"),h,1e-6f);
 auto middle=qwen35_vision_patch_embed(normalized,get("linear_fc1.weight"),get("linear_fc1.bias"),merged,merged);
 if(middle.size()>size_t(INT32_MAX))throw std::invalid_argument("vision merger exceeds CUDA index limit");
 float* dev=nullptr;check(cudaMalloc(&dev,middle.size()*sizeof(float)));
 try{check(cudaMemcpy(dev,middle.data(),middle.size()*sizeof(float),cudaMemcpyHostToDevice));gelu_exact<<<(middle.size()+255)/256,256>>>(dev,int(middle.size()));check(cudaGetLastError());check(cudaMemcpy(middle.data(),dev,middle.size()*sizeof(float),cudaMemcpyDeviceToHost));check(cudaFree(dev));dev=nullptr;}catch(...){if(dev)cudaFree(dev);throw;}
 return qwen35_vision_patch_embed(middle,get("linear_fc2.weight"),get("linear_fc2.bias"),merged,out);
}
}
