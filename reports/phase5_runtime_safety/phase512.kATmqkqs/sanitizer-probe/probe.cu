#include <cuda_runtime.h>
#include <cstdio>
__global__ void set(int* p) { *p = 17; }
int main() {
  int* p=nullptr; int h=0;
  if (cudaMalloc(&p,sizeof(int)) != cudaSuccess) return 1;
  set<<<1,1>>>(p);
  if (cudaGetLastError()!=cudaSuccess || cudaDeviceSynchronize()!=cudaSuccess || cudaMemcpy(&h,p,sizeof(h),cudaMemcpyDeviceToHost)!=cudaSuccess || cudaFree(p)!=cudaSuccess) return 2;
  std::printf("value=%d\n", h);
  return h==17?0:3;
}
