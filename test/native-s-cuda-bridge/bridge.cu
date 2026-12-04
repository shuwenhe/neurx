#include "bridge.h"
#include <cuda_runtime.h>
#include <cstdint>
#include <climits>

namespace {
int status(cudaError_t error) {
  if (error == cudaSuccess) return NEURX_CUDA_OK;
  if (error == cudaErrorNoDevice || error == cudaErrorInsufficientDriver || error == cudaErrorInitializationError)
    return NEURX_CUDA_UNAVAILABLE;
  return NEURX_CUDA_FAILURE;
}
struct DeviceBuffer {
  float *ptr = nullptr;
  ~DeviceBuffer() { if (ptr) cudaFree(ptr); }
  DeviceBuffer() = default;
  DeviceBuffer(const DeviceBuffer&) = delete;
  DeviceBuffer& operator=(const DeviceBuffer&) = delete;
};
__global__ void add(const float* a, const float* b, float* out, int64_t n) {
  const int64_t index = int64_t(blockIdx.x) * blockDim.x + threadIdx.x;
  if (index < n) out[index] = a[index] + b[index];
}
}
extern "C" int neurx_cuda_init(void) {
  int count = 0;
  cudaError_t error = cudaGetDeviceCount(&count);
  if (error != cudaSuccess) return status(error);
  if (count == 0) return NEURX_CUDA_UNAVAILABLE;
  return status(cudaFree(nullptr));
}
extern "C" int neurx_cuda_vector_add(const float* a, const float* b, float* output, int64_t count) {
  if (count < 0 || count > INT_MAX || (count && (!a || !b || !output))) return NEURX_CUDA_INVALID_ARGUMENT;
  if (count == 0) return NEURX_CUDA_OK;
  const size_t bytes = size_t(count) * sizeof(float);
  DeviceBuffer da, db, dc;
  cudaError_t e = cudaMalloc(reinterpret_cast<void**>(&da.ptr), bytes);
  if (e != cudaSuccess) return status(e);
  e = cudaMalloc(reinterpret_cast<void**>(&db.ptr), bytes);
  if (e != cudaSuccess) return status(e);
  e = cudaMalloc(reinterpret_cast<void**>(&dc.ptr), bytes);
  if (e != cudaSuccess) return status(e);
  e = cudaMemcpy(da.ptr, a, bytes, cudaMemcpyHostToDevice);
  if (e != cudaSuccess) return status(e);
  e = cudaMemcpy(db.ptr, b, bytes, cudaMemcpyHostToDevice);
  if (e != cudaSuccess) return status(e);
  add<<<unsigned((count + 255) / 256), 256>>>(da.ptr, db.ptr, dc.ptr, count);
  e = cudaGetLastError();
  if (e != cudaSuccess) return status(e);
  return status(cudaMemcpy(output, dc.ptr, bytes, cudaMemcpyDeviceToHost));
}
extern "C" int neurx_cuda_synchronize(void) { return status(cudaDeviceSynchronize()); }
extern "C" void neurx_cuda_shutdown(void) { (void)cudaDeviceSynchronize(); }
