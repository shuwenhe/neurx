#include <cuda_runtime.h>
#include <cstdio>
#define CHECK(x) do { auto e=(x); if(e!=cudaSuccess){std::fprintf(stderr,"%s:%d: %s\n",__FILE__,__LINE__,cudaGetErrorString(e)); return 1;} } while(0)
__global__ void fill(int* p) { p[threadIdx.x]=int(threadIdx.x)+7; }
int main(){int *p=nullptr; int h[32]={};CHECK(cudaMalloc(&p,sizeof(h)));fill<<<1,32>>>(p);CHECK(cudaGetLastError());CHECK(cudaDeviceSynchronize());CHECK(cudaMemcpy(h,p,sizeof(h),cudaMemcpyDeviceToHost));for(int i=0;i<32;++i)if(h[i]!=i+7)return 2;CHECK(cudaFree(p));std::puts("allocation, kernel, synchronization, copy, and free passed");}
