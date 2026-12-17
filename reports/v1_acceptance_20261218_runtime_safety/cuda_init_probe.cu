#include <cuda_runtime.h>
#include <cstdio>
int main(){int device=-1;cudaError_t e=cudaGetDevice(&device);std::printf("cudaGetDevice status=%d text=%s device=%d\n",int(e),cudaGetErrorString(e),device);return e==cudaSuccess?0:1;}
