#pragma once
#include <cuda_runtime.h>
#include <cuda_bf16.h>
#include <cmath>
namespace neurx::cuda::hybrid::kernels {
__device__ inline float round_if_bf16(float value, bool bf16) {
  return bf16 ? __bfloat162float(__float2bfloat16_rn(value)) : value;
}
// Deliberately sequential FP32 reduction baseline; no TF32 or implicit FMA.
__global__ void linear(const float* x,const float* w,float* y,int rows,int in,int out,bool bf16) {
  int i=blockIdx.x*blockDim.x+threadIdx.x;
  if(i>=rows*out)return;
  int row=i/out,col=i%out;float sum=0;
  for(int k=0;k<in;++k)sum+=x[row*in+k]*w[col*in+k];
  y[i]=round_if_bf16(sum,bf16);
}
__global__ void normalize_qg(const float* qg,const float* weight,float* q,float* gate,
                            int rows,int heads,int dim,float eps,bool bf16) {
  int row=blockIdx.x*blockDim.x+threadIdx.x;
  if(row>=rows*heads)return;
  float sum=0;for(int k=0;k<dim;++k){float x=qg[row*dim*2+k];sum+=x*x;}
  float inv=1.0f/sqrtf(sum/dim+eps);
  for(int k=0;k<dim;++k){q[row*dim+k]=round_if_bf16(qg[row*dim*2+k]*inv*(1+weight[k]),bf16);gate[row*dim+k]=qg[row*dim*2+dim+k];}
}
__global__ void normalize_k(float* k,const float* weight,int count,int dim,float eps,bool bf16) {
  int row=blockIdx.x*blockDim.x+threadIdx.x;if(row>=count)return;
  float sum=0;for(int d=0;d<dim;++d){float x=k[row*dim+d];sum+=x*x;}
  float inv=1.0f/sqrtf(sum/dim+eps);
  for(int d=0;d<dim;++d)k[row*dim+d]=round_if_bf16(k[row*dim+d]*inv*(1+weight[d]),bf16);
}
__global__ void partial_rope(float* x,int rows,int heads,int dim,int rotary,int offset,float theta,bool bf16) {
  int i=blockIdx.x*blockDim.x+threadIdx.x;int half=rotary/2;
  if(i>=rows*heads*half)return;
  int f=i%half,row=i/half,t=row/heads;
  float angle=(offset+t)*powf(theta,-2.0f*f/rotary);
  float cs=round_if_bf16(cosf(angle),bf16),sn=round_if_bf16(sinf(angle),bf16);
  float a=x[row*dim+f],b=x[row*dim+half+f];
  x[row*dim+f]=round_if_bf16(round_if_bf16(a*cs,bf16)-round_if_bf16(b*sn,bf16),bf16);
  x[row*dim+half+f]=round_if_bf16(round_if_bf16(b*cs,bf16)+round_if_bf16(a*sn,bf16),bf16);
}
// One thread per output feature and constant workspace. Recompute scores
// in the BF16 path to apply the probability cast before the value dot product.
__device__ float attention_score(const float* query, const float* key, int dim,
                                 float scale, bool bf16) {
  float dot=0;
  for(int f=0;f<dim;++f)dot+=query[f]*key[f];
  return round_if_bf16(round_if_bf16(dot,bf16)*scale,bf16);
}
__global__ void gated_gqa(const float* q,const float* gate,const float* keys,const float* values,
                         float* output,int rows,int past,int qh,int kh,int dim,bool bf16) {
  int i=blockIdx.x*blockDim.x+threadIdx.x;if(i>=rows*qh*dim)return;
  int d=i%dim,h=(i/dim)%qh,t=i/(dim*qh),kv=h/(qh/kh),visible=past+t+1;
  const float* query=q+(t*qh+h)*dim;
  float maxscore=-INFINITY,denom=0,sum=0,scale=1.0f/sqrtf(float(dim));
  for(int s=0;s<visible;++s){
    const int offset=(s*kh+kv)*dim;
    maxscore=fmaxf(maxscore,attention_score(query,keys+offset,dim,scale,bf16));
  }
  for(int s=0;s<visible;++s){
    const int offset=(s*kh+kv)*dim;
    const float p=expf(attention_score(query,keys+offset,dim,scale,bf16)-maxscore);
    denom+=p;
    if(!bf16)sum+=p*values[offset+d];
  }
  if(bf16) {
    for(int s=0;s<visible;++s){
      const int offset=(s*kh+kv)*dim;
      const float p=expf(attention_score(query,keys+offset,dim,scale,true)-maxscore)/denom;
      sum+=round_if_bf16(p,true)*values[offset+d];
    }
  } else {
    sum/=denom;
  }
  float g=gate[i],e=expf(-fabsf(g)),sig=g>=0?1.0f/(1.0f+e):e/(1.0f+e);
  output[i]=round_if_bf16(round_if_bf16(sum,bf16)*round_if_bf16(sig,bf16),bf16);
}
}
