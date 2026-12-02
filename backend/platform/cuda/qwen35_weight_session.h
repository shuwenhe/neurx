#pragma once
#include "../../../src/runtime/model/qwen35_checkpoint_binding.h"
#include <cstdint>
#include <cuda_runtime_api.h>
#include <memory>
#include <string>
namespace neurx::cuda::hybrid {
struct WeightCacheStats {
  uint64_t hits=0, misses=0, resident_bytes=0, peak_bytes=0, bytes_read=0, h2d_bytes=0, evictions=0;
};
struct GpuWeightBuffer;
// The caller must retain the lease until all GPU work using data() completes.
class GpuWeightLease {
 public:
  const void* data() const;
  uint64_t size() const;
  // Record after submitting work and before releasing this lease.
  void record_use(cudaStream_t stream) const;
 private:
  explicit GpuWeightLease(std::shared_ptr<GpuWeightBuffer> buffer) : buffer_(std::move(buffer)) {}
  std::shared_ptr<GpuWeightBuffer> buffer_;
  friend class Qwen35WeightSession;
};
// Read-only checkpoint views and synchronous BF16 uploads. A session is bound to
// the CUDA device current at construction. No asynchronous transfer is hidden.
class Qwen35WeightSession {
 public:
  Qwen35WeightSession(const std::string& path, uint64_t gpu_budget_bytes);
  ~Qwen35WeightSession();
  Qwen35WeightSession(const Qwen35WeightSession&)=delete;
  Qwen35WeightSession& operator=(const Qwen35WeightSession&)=delete;
  neurx::runtime::model::Qwen35LayerBinding layer(size_t index) const;
  GpuWeightLease weight(size_t layer, const std::string& name);
  GpuWeightLease expert(size_t layer, uint64_t expert_id, bool gate_up);
  WeightCacheStats stats() const;
 private:
  struct Impl;
  std::unique_ptr<Impl> impl_;
};
}
