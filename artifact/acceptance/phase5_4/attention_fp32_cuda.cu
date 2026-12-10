#include <cuda_runtime.h>
#include <cuda_bf16.h>
#include <cmath>
#include <fstream>
#include <iostream>
#include <vector>
#define CK(x) do { cudaError_t e=(x); if(e!=cudaSuccess){std::cerr<<cudaGetErrorString(e)<<" at "<<__LINE__<<'\n';return 2;} } while(0)
__global__ void diagnostic(const float* q,float* scores,float* output,int n,int h,int heads,int dim){
 int i=blockIdx.x*blockDim.x+threadIdx.x;if(i>=n*heads)return;int row=i/heads,head=i%heads;float* scratch=scores+size_t(i)*n;float maximum=-INFINITY;float scale=rsqrtf(float(dim));
 for(int k=0;k<n;++k){float dot=0;for(int d=0;d<dim;++d)dot+=q[size_t(row)*3*h+head*dim+d]*q[size_t(k)*3*h+h+head*dim+d];scratch[k]=dot*scale;maximum=fmaxf(maximum,scratch[k]);}
 float sum=0;for(int k=0;k<n;++k)sum+=expf(scratch[k]-maximum);
 for(int d=0;d<dim;++d){float value=0;for(int k=0;k<n;++k)value+=(expf(scratch[k]-maximum)/sum)*q[size_t(k)*3*h+2*h+head*dim+d];output[size_t(row)*h+head*dim+d]=__bfloat162float(__float2bfloat16_rn(value));}}
int main(int argc,char**argv){if(argc!=3)return 1;int n=220,h=1152,heads=16;std::vector<float> q(size_t(n)*3*h),o(size_t(n)*h);std::ifstream f(argv[1],std::ios::binary);if(!f.read((char*)q.data(),q.size()*sizeof(float)))return 1;float *dq,*ds,*dout;CK(cudaMalloc(&dq,q.size()*4));CK(cudaMalloc(&ds,size_t(n)*heads*n*4));CK(cudaMalloc(&dout,o.size()*4));CK(cudaMemcpy(dq,q.data(),q.size()*4,cudaMemcpyHostToDevice));cudaEvent_t start,end;CK(cudaEventCreate(&start));CK(cudaEventCreate(&end));CK(cudaEventRecord(start));diagnostic<<<(n*heads+127)/128,128>>>(dq,ds,dout,n,h,heads,72);CK(cudaGetLastError());CK(cudaEventRecord(end));CK(cudaEventSynchronize(end));float ms;CK(cudaEventElapsedTime(&ms,start,end));CK(cudaMemcpy(o.data(),dout,o.size()*4,cudaMemcpyDeviceToHost));std::ofstream out(argv[2],std::ios::binary);out.write((char*)o.data(),o.size()*4);std::cout<<"kernel_ms="<<ms<<" allocated_bytes="<<(q.size()+size_t(n)*heads*n+o.size())*4<<'\n';CK(cudaEventDestroy(start));CK(cudaEventDestroy(end));CK(cudaFree(dq));CK(cudaFree(ds));CK(cudaFree(dout));return out?0:1;}
