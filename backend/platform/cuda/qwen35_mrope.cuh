#pragma once
#include <cuda_bf16.h>
#include <cuda_runtime.h>
#include <cmath>

namespace neurx::cuda::hybrid::kernels {
__device__ inline float mrope_round(float value, bool bf16) {
  return bf16 ? __bfloat162float(__float2bfloat16_rn(value)) : value;
}
// Row-major Q/K, with one position for each axis per token. section_h and
// section_w control the interleaved H/W frequency slots; all others use T.
// Caller validates shapes, rotary parity, sections, and device pointers.
__global__ void multimodal_partial_rope(float* x,int rows,int heads,int dim,int rotary,
    const int* time,const int* height,const int* width,int section_h,int section_w,
    float theta,bool bf16) {
  const int i=blockIdx.x*blockDim.x+threadIdx.x, half=rotary/2;
  if(i>=rows*heads*half)return;
  const int f=i%half,row=i/half,token=row/heads;
  int pos=time[token];
  if(f%3==1 && f<3*section_h) pos=height[token];
  if(f%3==2 && f<3*section_w) pos=width[token];
  const float angle=pos*powf(theta,-2.0f*f/rotary);
  const float cs=mrope_round(cosf(angle),bf16), sn=mrope_round(sinf(angle),bf16);
  const float a=x[row*dim+f], b=x[row*dim+half+f];
  x[row*dim+f]=mrope_round(mrope_round(a*cs,bf16)-mrope_round(b*sn,bf16),bf16);
  x[row*dim+half+f]=mrope_round(mrope_round(b*cs,bf16)+mrope_round(a*sn,bf16),bf16);
}
}
