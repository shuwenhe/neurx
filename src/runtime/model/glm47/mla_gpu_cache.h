#pragma once
#include <cuda_runtime.h>
#include <cstddef>
#include <cstdint>
#include <memory>
#include <vector>
namespace neurx::glm47 {
struct MlaGpuCacheSnapshot {std::vector<float> latent,rotary;};
// FP32 GLM cache. The borrowed CUDA stream must outlive the cache and callers
// must keep the input allocation alive and ledger-registered. Each operation
// completes its events before returning; this is not an async inference API.
class MlaGpuCache {
 public:
  MlaGpuCache(size_t layers,size_t capacity,size_t context,int device,cudaStream_t stream);
  ~MlaGpuCache();
  MlaGpuCache(const MlaGpuCache&)=delete;MlaGpuCache& operator=(const MlaGpuCache&)=delete;
  void append(size_t layer,size_t position,const float* device_latent_and_rotary,uint64_t input_id,uintptr_t input_owner);
  size_t size(size_t layer) const;
  size_t bytes() const;
  MlaGpuCacheSnapshot read_layer(size_t layer) const;
 private:struct Impl;std::unique_ptr<Impl> impl_;
};
}
