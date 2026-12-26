#pragma once
#include <cstddef>
#include <cstdint>
#include <memory>
#include <string>
namespace neurx::glm47 {
// A borrowed, ledger-registered, device-0 FP32 allocation. The caller retains
// ownership and must keep it alive for the entire synchronous forward call.
struct GpuTensorBuffer { uint64_t id=0; uintptr_t owner=0; void* pointer=nullptr; size_t bytes=0; };
// Experimental single-position synchronous decoder; not a serving interface.
// One sequential position per forward_next; separate sessions are isolated.
// Concurrent destruction and cancellation are not supported.
class GlmGpuDecoder {
 public:
  explicit GlmGpuDecoder(const std::string& checkpoint,size_t expert_slots=8,size_t capacity=1);
  ~GlmGpuDecoder();
  GlmGpuDecoder(const GlmGpuDecoder&)=delete;
  GlmGpuDecoder& operator=(const GlmGpuDecoder&)=delete;
  void forward(const GpuTensorBuffer& input,const GpuTensorBuffer& output);
  void forward_next(const GpuTensorBuffer& input,const GpuTensorBuffer& output);
  size_t position() const;
  size_t kv_bytes() const;
  void reset();
 private:
  struct Impl;
  std::unique_ptr<Impl> impl_;
};
}
