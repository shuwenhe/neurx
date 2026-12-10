#include <cuda_runtime.h>
#include <cuda_bf16.h>
#include <fstream>
#include <vector>
#include <cmath>
#include <iostream>
__device__ float bf(float x){return __bfloat162float(__float2bfloat16_rn(x));}
__global__ void probe(const float* q,float* s,float* p,int n,int h,int heads,int dim){int i=blockIdx.x*blockDim.x+threadIdx.x;if(i>=n*heads)return;int row=i/heads,head=i%heads;float* score=s+size_t(i)*n;float maximum=-INFINITY;float scale=rsqrtf(float(dim));for(int k=0;k<n;++k){float dot=0;for(int d=0;d<dim;++d)dot+=q[size_t(row)*3*h+head*dim+d]*q[size_t(k)*3*h+h+head*dim+d];score[k]=bf(bf(dot)*scale);maximum=fmaxf(maximum,score[k]);}float sum=0;for(int k=0;k<n;++k)sum+=expf(score[k]-maximum);for(int k=0;k<n;++k)p[size_t(i)*n+k]=bf(expf(score[k]-maximum)/sum);}
int main(){int n=220,h=1152,heads=16;std::vector<float> q(size_t(n)*3*h),s(size_t(n)*heads*n),p(s.size());std::ifstream f("/tmp/neurx_phase53/native_attention_rope_output.f32",std::ios::binary);if(!f.read((char*)q.data(),q.size()*4))return 1;float *dq,*ds,*dp;if(cudaMalloc(&dq,q.size()*4)||cudaMalloc(&ds,s.size()*4)||cudaMalloc(&dp,p.size()*4))return 2;cudaMemcpy(dq,q.data(),q.size()*4,cudaMemcpyHostToDevice);probe<<<(n*heads+127)/128,128>>>(dq,ds,dp,n,h,heads,72);if(cudaDeviceSynchronize()!=cudaSuccess)return 3;cudaMemcpy(s.data(),ds,s.size()*4,cudaMemcpyDeviceToHost);cudaMemcpy(p.data(),dp,p.size()*4,cudaMemcpyDeviceToHost);std::ofstream a("/tmp/neurx_phase53/scores.f32",std::ios::binary),b("/tmp/neurx_phase53/probs.f32",std::ios::binary);a.write((char*)s.data(),s.size()*4);b.write((char*)p.data(),p.size()*4);cudaFree(dq);cudaFree(ds);cudaFree(dp);return a&&b?0:4;}
