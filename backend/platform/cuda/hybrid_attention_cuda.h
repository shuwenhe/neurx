#pragma once
#include <cstdint>
#include <memory>
#include <vector>

namespace neurx::cuda::hybrid {
// B=1 text-only attention. Weights row-major [out,in]. BF16 mode rounds
// activation boundaries while retaining FP32 storage and accumulation.
// Build contract: --fmad=false, no --use_fast_math; changed math flags require
// independent numerical revalidation. Calls synchronize the default stream.
struct AttentionConfig {
  int hidden, query_heads, kv_heads, head_dim, rotary_dim, context, max_chunk;
  double theta, epsilon;
  bool bf16 = false;
  int mrope_height_section = 0, mrope_width_section = 0;
};
struct Qwen35MropePositions { std::vector<int> time, height, width; };
struct AttentionWeights { std::vector<float> qg,k,v,o,qnorm,knorm; };
struct AttentionTrace { std::vector<float> output,q,k,v,attention; };
class FullAttentionSession {
 public:
  // Budget covers every cudaMalloc in this session including weights/workspace.
  // Headroom is additionally preserved against measured free memory.
  FullAttentionSession(const AttentionConfig&,const AttentionWeights&,
                       uint64_t budget_bytes,uint64_t headroom_bytes);
  ~FullAttentionSession();
  FullAttentionSession(const FullAttentionSession&)=delete;
  FullAttentionSession& operator=(const FullAttentionSession&)=delete;
  AttentionTrace forward(const std::vector<float>& input,int position,bool trace=false,
                         const Qwen35MropePositions* mrope=nullptr);
  void reset();
  int length() const;
  uint64_t allocated_bytes() const;
 private:
  struct Impl;
  std::unique_ptr<Impl> impl_;
};
}
