#include "../../backend/platform/cuda/qwen35_weight_session.h"
#include "../../backend/platform/cuda/qwen35_cached_router.h"
#include <cuda_bf16.h>
#include <cuda_runtime.h>
#include <cstdio>
#include <stdexcept>
#include <vector>
using namespace neurx::cuda::hybrid;
static void check(cudaError_t e) { if(e!=cudaSuccess) throw std::runtime_error(cudaGetErrorString(e)); }
int main(int argc,char** argv) {
  if(argc!=2) return 2;
  try {
    constexpr int hidden=2048, experts=256;
    Qwen35WeightSession session(argv[1],1024*1024);
    std::vector<__nv_bfloat16> x(hidden);
    for(int i=0;i<hidden;++i) x[i]=__float2bfloat16_rn(float((i%17)-8)/16.0f);
    __nv_bfloat16* dx=nullptr; float* dy=nullptr;
    check(cudaMalloc(&dx,hidden*sizeof(*dx)));check(cudaMalloc(&dy,experts*sizeof(*dy)));
    check(cudaMemcpy(dx,x.data(),hidden*sizeof(*dx),cudaMemcpyHostToDevice));
    cudaStream_t stream;check(cudaStreamCreate(&stream));
    {
      auto w=session.weight(0,"mlp.gate.weight");
      launch_cached_router(w,dx,dy,1,hidden,experts,stream);
      cudaEvent_t done;check(cudaEventCreateWithFlags(&done,cudaEventDisableTiming));
      check(cudaEventRecord(done,stream));check(cudaEventSynchronize(done));check(cudaEventDestroy(done));
    }
    { auto other=session.weight(0,"input_layernorm.weight"); }
    auto stats=session.stats();
    if(stats.evictions!=1) throw std::runtime_error("completed GPU use not evicted");
    std::fprintf(stderr,"cache_peak=%llu read=%llu h2d=%llu hits=%llu misses=%llu evictions=%llu\n",
      (unsigned long long)stats.peak_bytes,(unsigned long long)stats.bytes_read,
      (unsigned long long)stats.h2d_bytes,(unsigned long long)stats.hits,
      (unsigned long long)stats.misses,(unsigned long long)stats.evictions);
    std::vector<float> out(experts); check(cudaMemcpy(out.data(),dy,experts*sizeof(float),cudaMemcpyDeviceToHost));
    for(float v:out) std::printf("%.9g\n",v);
    check(cudaStreamDestroy(stream));check(cudaFree(dx));check(cudaFree(dy));
  } catch(const std::exception& e) { std::fprintf(stderr,"%s\n",e.what());return 1; }
}
