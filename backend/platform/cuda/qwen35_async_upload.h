#pragma once
#include "../../../src/runtime/model/mapped_weight_store.h"
#include <cuda_runtime_api.h>
#include <cstdint>
#include <memory>
namespace neurx::cuda::hybrid {
// Explicit-lifetime experimental transfer primitive; it is not yet part of
// Qwen35WeightSession. Caller records every consumer stream before close().
class AsyncWeightUpload {
 public:
  AsyncWeightUpload(const neurx::runtime::model::TensorSlice& slice,uint64_t byte_budget,cudaStream_t copy_stream);
  ~AsyncWeightUpload();
  AsyncWeightUpload(const AsyncWeightUpload&)=delete;
  AsyncWeightUpload& operator=(const AsyncWeightUpload&)=delete;
  const void* data() const;
  void wait_on(cudaStream_t stream) const;
  void record_use(cudaStream_t stream);
  // Explicitly drains outstanding use and releases pinned and device memory.
  void close();
 private:
  struct Impl;
  std::unique_ptr<Impl> impl_;
};
}
