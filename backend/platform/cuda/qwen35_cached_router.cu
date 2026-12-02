#include "qwen35_cached_router.h"
#include "hybrid_moe_bf16.h"
#include <climits>
#include <stdexcept>
namespace neurx::cuda::hybrid {
void launch_cached_router(const GpuWeightLease& weights,const void* input,float* output,
                          int tokens,int hidden,int experts,cudaStream_t stream) {
  if(!input || !output || tokens<=0 || hidden<=0 || experts<=0 ||
     uint64_t(hidden)*uint64_t(experts)*2 != weights.size() ||
     uint64_t(tokens)*uint64_t(experts)>uint64_t(INT_MAX-255))
    throw std::invalid_argument("cached router shape mismatch");
  launch_router_bf16(input,weights.data(),output,tokens,hidden,experts,stream);
  try { weights.record_use(stream); } catch (...) { cudaStreamSynchronize(stream); throw; }
}
}
