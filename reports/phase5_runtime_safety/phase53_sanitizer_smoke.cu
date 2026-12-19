#include <cuda_runtime.h>
int main() { void* p=nullptr; if (cudaMalloc(&p, 4) != cudaSuccess) return 2; return cudaFree(p) == cudaSuccess ? 0 : 3; }
