#include "../../backend/platform/cuda/qwen35_mrope.cuh"
#include "../../backend/platform/cuda/gated_attention_kernels.cuh"
#include <cuda_runtime.h>
#include <cassert>
#include <cmath>
#include <vector>
using namespace neurx::cuda::hybrid::kernels;
int main() {
  constexpr int rows=2,heads=1,dim=8,rotary=8;
  const std::vector<float> source={1,2,3,4,5,6,7,8, 8,7,6,5,4,3,2,1};
  const std::vector<int> t={1,4}, h={2,5}, w={3,6};
  float* data=nullptr; int *dt=nullptr,*dh=nullptr,*dw=nullptr;
  assert(cudaMalloc(&data,source.size()*sizeof(float))==cudaSuccess);
  assert(cudaMalloc(&dt,rows*sizeof(int))==cudaSuccess);
  assert(cudaMalloc(&dh,rows*sizeof(int))==cudaSuccess);
  assert(cudaMalloc(&dw,rows*sizeof(int))==cudaSuccess);
  assert(cudaMemcpy(data,source.data(),source.size()*sizeof(float),cudaMemcpyHostToDevice)==cudaSuccess);
  assert(cudaMemcpy(dt,t.data(),rows*sizeof(int),cudaMemcpyHostToDevice)==cudaSuccess);
  assert(cudaMemcpy(dh,h.data(),rows*sizeof(int),cudaMemcpyHostToDevice)==cudaSuccess);
  assert(cudaMemcpy(dw,w.data(),rows*sizeof(int),cudaMemcpyHostToDevice)==cudaSuccess);
  multimodal_partial_rope<<<1,32>>>(data,rows,heads,dim,rotary,dt,dh,dw,1,1,10000.0f,false);
  std::vector<float> out(source.size());
  assert(cudaMemcpy(out.data(),data,out.size()*sizeof(float),cudaMemcpyDeviceToHost)==cudaSuccess);
  for(int row=0;row<rows;++row) for(int f=0;f<rotary/2;++f) {
    const int position=f==1?h[row]:f==2?w[row]:t[row];
    const float angle=position*std::pow(10000.0f,-2.0f*f/rotary);
    const float a=source[row*dim+f],b=source[row*dim+rotary/2+f];
    assert(std::abs(out[row*dim+f]-(a*std::cos(angle)-b*std::sin(angle)))<1e-5);
    assert(std::abs(out[row*dim+rotary/2+f]-(b*std::cos(angle)+a*std::sin(angle)))<1e-5);
  }
  // When all three axes equal the text offset, the existing BF16 path is exact.
  assert(cudaMemcpy(data,source.data(),source.size()*sizeof(float),cudaMemcpyHostToDevice)==cudaSuccess);
  int same[2]={1,2};
  assert(cudaMemcpy(dt,same,sizeof(same),cudaMemcpyHostToDevice)==cudaSuccess);
  assert(cudaMemcpy(dh,same,sizeof(same),cudaMemcpyHostToDevice)==cudaSuccess);
  assert(cudaMemcpy(dw,same,sizeof(same),cudaMemcpyHostToDevice)==cudaSuccess);
  multimodal_partial_rope<<<1,32>>>(data,rows,heads,dim,rotary,dt,dh,dw,1,1,10000.0f,true);
  assert(cudaMemcpy(out.data(),data,out.size()*sizeof(float),cudaMemcpyDeviceToHost)==cudaSuccess);
  assert(cudaMemcpy(data,source.data(),source.size()*sizeof(float),cudaMemcpyHostToDevice)==cudaSuccess);
  partial_rope<<<1,32>>>(data,rows,heads,dim,rotary,1,10000.0f,true);
  std::vector<float> text(out.size());
  assert(cudaMemcpy(text.data(),data,text.size()*sizeof(float),cudaMemcpyDeviceToHost)==cudaSuccess);
  assert(text==out);
  cudaFree(data);cudaFree(dt);cudaFree(dh);cudaFree(dw);
}
