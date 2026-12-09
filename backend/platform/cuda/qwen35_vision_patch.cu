#include "qwen35_vision_patch.h"
#include "qwen35_vision_observer.h"
#include <cublas_v2.h>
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
void check(cudaError_t e) { if(e!=cudaSuccess) throw std::runtime_error(cudaGetErrorString(e)); }
void check_blas(cublasStatus_t s) { if(s!=CUBLAS_STATUS_SUCCESS)throw std::runtime_error("vision projection cuBLAS failure: "+std::to_string(int(s))); }
struct Buffer {
  float* ptr=nullptr;
  explicit Buffer(size_t n) {check(cudaMalloc(&ptr,n*sizeof(float)));}
  ~Buffer() {if(ptr)cudaFree(ptr);}
  Buffer(const Buffer&)=delete;Buffer& operator=(const Buffer&)=delete;
};
struct Blas {
  cublasHandle_t handle=nullptr;
  Blas(){check_blas(cublasCreate(&handle));try{check_blas(cublasSetMathMode(handle,CUBLAS_PEDANTIC_MATH));}catch(...){cublasDestroy(handle);throw;}}
  ~Blas(){if(handle)cublasDestroy(handle);}
  Blas(const Blas&)=delete;Blas& operator=(const Blas&)=delete;
};
__global__ void round_bf16(float* x,int n){int i=blockIdx.x*blockDim.x+threadIdx.x;if(i<n)x[i]=__bfloat162float(__float2bfloat16_rn(x[i]));}
__global__ void add_bias(float* out,const float* bias,int n,int hidden){int i=blockIdx.x*blockDim.x+threadIdx.x;if(i<n)out[i]=__bfloat162float(__float2bfloat16_rn(out[i]+bias[i%hidden]));}
}
std::vector<float> qwen35_vision_patch_embed(const std::vector<float>& pixels,
    const std::vector<float>& weights,const std::vector<float>& bias,int width,int hidden) {
  if(width<=0 || hidden<=0 || pixels.empty() || pixels.size()%size_t(width) ||
     weights.size()!=uint64_t(width)*uint64_t(hidden) || bias.size()!=size_t(hidden))
    throw std::invalid_argument("vision patch projection shape mismatch");
  const size_t rows=pixels.size()/size_t(width);
  if(rows>size_t(INT_MAX)/size_t(hidden) || pixels.size()>size_t(INT_MAX) || weights.size()>size_t(INT_MAX))
    throw std::invalid_argument("vision patch projection span exceeds CUDA limits");
  for(const auto* v:{&pixels,&weights,&bias})
    if(!std::all_of(v->begin(),v->end(),[](float x){return std::isfinite(x);}))
      throw std::invalid_argument("vision patch projection requires finite inputs");
  const size_t output_size=rows*size_t(hidden);
  const uint64_t bytes=(uint64_t(pixels.size())+weights.size()+bias.size()+output_size)*sizeof(float);
  size_t free=0,total=0;check(cudaMemGetInfo(&free,&total));
  constexpr uint64_t headroom=512ULL<<20;
  if(free<headroom || bytes>free-headroom)throw std::runtime_error("vision patch GPU memory admission rejected");
  Buffer dp(pixels.size()),dw(weights.size()),db(bias.size()),dout(output_size);
  check(cudaMemcpy(dp.ptr,pixels.data(),pixels.size()*sizeof(float),cudaMemcpyHostToDevice));
  check(cudaMemcpy(dw.ptr,weights.data(),weights.size()*sizeof(float),cudaMemcpyHostToDevice));
  check(cudaMemcpy(db.ptr,bias.data(),bias.size()*sizeof(float),cudaMemcpyHostToDevice));
  round_bf16<<<(pixels.size()+255)/256,256>>>(dp.ptr,int(pixels.size()));
  round_bf16<<<(weights.size()+255)/256,256>>>(dw.ptr,int(weights.size()));check(cudaGetLastError());
  observe_vision_device("input",dp.ptr,rows,width);observe_vision_device("weight",dw.ptr,hidden,width);observe_vision_device("bias",db.ptr,1,hidden);
  Blas blas;const float alpha=1.0f,beta=0.0f;
  check_blas(cublasSgemm(blas.handle,CUBLAS_OP_T,CUBLAS_OP_N,hidden,int(rows),width,&alpha,dw.ptr,width,dp.ptr,width,&beta,dout.ptr,hidden));
  observe_vision_device("gemm_pre_bias",dout.ptr,rows,hidden);
  add_bias<<<(output_size+255)/256,256>>>(dout.ptr,db.ptr,int(output_size),hidden);check(cudaGetLastError());
  observe_vision_device("output",dout.ptr,rows,hidden);
  std::vector<float> result(output_size);
  check(cudaMemcpy(result.data(),dout.ptr,output_size*sizeof(float),cudaMemcpyDeviceToHost));
  if(!std::all_of(result.begin(),result.end(),[](float x){return std::isfinite(x);}))throw std::runtime_error("nonfinite vision patch projection");
  return result;
}
}
