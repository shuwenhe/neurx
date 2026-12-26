#pragma once
#include "decoder_gpu.h"
#include <memory>
#include <string>
namespace neurx::glm47 {
// Synchronous experimental output head. All four buffers must be distinct,
// device-0 ledger registrations owned by the caller. The allowed mask has one
// byte per vocabulary ID. UINT32_MAX reports nonfinite logits or no allowed ID.
bool glm_gpu_is_stop_token(uint32_t token) noexcept;
class GlmGpuOutputHead {
 public:
  explicit GlmGpuOutputHead(const std::string& checkpoint);
  ~GlmGpuOutputHead();
  GlmGpuOutputHead(const GlmGpuOutputHead&)=delete;
  GlmGpuOutputHead& operator=(const GlmGpuOutputHead&)=delete;
  void forward(const GpuTensorBuffer& hidden,const GpuTensorBuffer& allowed,const GpuTensorBuffer& logits,const GpuTensorBuffer& selected);
 private:
  struct Impl;std::unique_ptr<Impl> impl_;
};
}
