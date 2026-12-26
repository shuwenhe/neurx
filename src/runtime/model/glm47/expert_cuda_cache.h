#pragma once
#include "gguf_reader.h"
#include "../../../../backend/platform/cuda/cuda_resource_use.cuh"
#include <cuda_runtime.h>
#include <cstddef>
#include <cstdint>
#include <functional>
#include <memory>
namespace neurx::glm47 {
struct ExpertCudaCacheStats{size_t hits=0,misses=0,evictions=0,bytes_transferred=0;};
// Fixed-shape, synchronous component cache. Reader and borrowed stream must
// outlive this object. Access callbacks receive a read-only pointer and may submit only
// on the provided stream and must not retain device pointers. Not serving-ready.
class ExpertCudaCache {
 public:
  ExpertCudaCache(const GgufReader& reader,size_t slots,int device,cudaStream_t stream);
  ~ExpertCudaCache();ExpertCudaCache(const ExpertCudaCache&)=delete;ExpertCudaCache& operator=(const ExpertCudaCache&)=delete;
  void with_expert(size_t layer,size_t expert,const std::function<void(const void*,cudaStream_t)>& use);
  // Reserves the cached expert and all caller buffers atomically. The callback
  // receives expert as pointer 0 and the caller buffers in request order.
  void with_expert_group(size_t layer,size_t expert,const std::vector<CudaResourceTransaction::Request>& buffers,const std::function<void(void*const*,cudaStream_t)>& use);
  ExpertCudaCacheStats stats()const;
 private:struct Impl;std::unique_ptr<Impl> impl_;
};
}
