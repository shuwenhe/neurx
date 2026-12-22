#include "hybrid_moe_bf16.h"
#include <cuda_bf16.h>
#include <cuda_runtime.h>
#include "cuda_resource_use.cuh"
#include "attention_cancellation.h"
#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <limits>
#include <mutex>
#include <stdexcept>
#include <utility>
#include <string>

namespace neurx::cuda::hybrid {
#ifdef NEURX_TEST_FAILURE_INJECTION
static uintptr_t phase514411_moe_owner = 0;
static std::vector<void*> phase514411_moe_allocs;
uintptr_t neurx_test_last_moe_session_ledger_owner() { return phase514411_moe_owner; }
void* neurx_test_last_moe_session_allocation(int i) {
  return i>=0 && i<int(phase514411_moe_allocs.size()) ? phase514411_moe_allocs[i] : nullptr;
}
int neurx_test_moe_session_allocation_count() { return int(phase514411_moe_allocs.size()); }
#endif
namespace {
using B=__nv_bfloat16;
void ck(cudaError_t e){if(e!=cudaSuccess)throw std::runtime_error(cudaGetErrorString(e));}
float silu(float x){return x/(1.f+std::exp(-x));}
int blocks(int n){return (n+255)/256;}
__device__ float f(B x){return __bfloat162float(x);}
__device__ B b(float x){return __float2bfloat16_rn(x);}
__device__ float round_bf16(float x, bool enabled){return enabled ? f(b(x)) : x;}
__device__ float gated_product(float gate,float up,bool rounded){
  const float silu=gate/(1.f+expf(-gate));
  return round_bf16(round_bf16(silu,rounded)*up,rounded);
}
inline B hb(float x){return __float2bfloat16_rn(x);}
void finite(const std::vector<float>& values,const char* what){
  for(float v:values)if(!std::isfinite(v))throw std::invalid_argument(std::string("nonfinite ")+what);
}
__global__ void cast_bf16(const float* src,B* dst,int n){
  int i=blockIdx.x*blockDim.x+threadIdx.x;
  if(i<n)dst[i]=b(src[i]);
}
__global__ void linear_router(const B* x,const B* w,float* logits,int tokens,int hidden,int experts){
  int i=blockIdx.x*blockDim.x+threadIdx.x;
  if(i>=tokens*experts)return;
  int t=i/experts,e=i%experts;
  float sum=0;
  for(int h=0;h<hidden;++h)sum+=f(x[t*hidden+h])*f(w[e*hidden+h]);
  logits[i]=sum;
}
__global__ void clear(float* out,int n){
  int i=blockIdx.x*blockDim.x+threadIdx.x;
  if(i<n)out[i]=0;
}
__global__ void clear_bf16(B* out,int n){
  int i=blockIdx.x*blockDim.x+threadIdx.x;
  if(i<n)out[i]=b(0.f);
}
__global__ void shared_gate_up(const B* x,const B* gate_w,const B* up_w,float* gate,float* up,int hidden,int inter,bool rounded){
  int i=blockIdx.x*blockDim.x+threadIdx.x;
  if(i>=inter)return;
  float g=0,u=0;
  for(int h=0;h<hidden;++h){
    float xv=f(x[h]);
    g+=xv*f(gate_w[i*hidden+h]);
    u+=xv*f(up_w[i*hidden+h]);
  }
  gate[i]=round_bf16(g,rounded);up[i]=round_bf16(u,rounded);
}
__global__ void shared_down(const float* gate,const float* up,const B* down,float* out,int hidden,int inter,bool rounded){
  int h=blockIdx.x*blockDim.x+threadIdx.x;
  if(h>=hidden)return;
  float sum=0;
  for(int i=0;i<inter;++i)sum+=f(down[h*inter+i])*gated_product(gate[i],up[i],rounded);
  out[h]=round_bf16(sum,rounded);
}
__global__ void shared_gate_scalar(const B* x,const B* w,float* out,int hidden,bool rounded){
  float s=0;
  for(int h=0;h<hidden;++h)s+=f(x[h])*f(w[h]);
  out[0]=round_bf16(1.f/(1.f+expf(-round_bf16(s,rounded))),rounded);
}
__global__ void scale_vec(float* out,const float* scale,int n,bool rounded){
  int i=blockIdx.x*blockDim.x+threadIdx.x;
  if(i<n)out[i]=round_bf16(out[i]*scale[0],rounded);
}
__global__ void expert_gate_up(const B* x,const B* gate_up,float* gate,float* up,int hidden,int inter,bool rounded){
  int i=blockIdx.x*blockDim.x+threadIdx.x;
  if(i>=inter)return;
  float g=0,u=0;
  for(int h=0;h<hidden;++h){
    float xv=f(x[h]);
    g+=xv*f(gate_up[i*hidden+h]);
    u+=xv*f(gate_up[(inter+i)*hidden+h]);
  }
  gate[i]=round_bf16(g,rounded);up[i]=round_bf16(u,rounded);
}
__global__ void expert_down_accum(const float* gate,const float* up,const B* down,float weight,float* out,int hidden,int inter,bool rounded){
  int h=blockIdx.x*blockDim.x+threadIdx.x;
  if(h>=hidden)return;
  float sum=0;
  for(int i=0;i<inter;++i)sum+=f(down[h*inter+i])*gated_product(gate[i],up[i],rounded);
  out[h]=round_bf16(out[h]+round_bf16(weight*round_bf16(sum,rounded),rounded),rounded);
}
__global__ void add(float* a,const float* b,int n){
  int i=blockIdx.x*blockDim.x+threadIdx.x;
  if(i<n)a[i]+=b[i];
}
__global__ void bf16_round_inplace(float* v,int n){
  int i=blockIdx.x*blockDim.x+threadIdx.x;
  if(i<n)v[i]=f(b(v[i]));
}
}

void launch_router_bf16(const void* input,const void* weight,float* output,
                        int tokens,int hidden,int experts,cudaStream_t stream) {
  linear_router<<<blocks(tokens*experts),256,0,stream>>>(static_cast<const B*>(input),
      static_cast<const B*>(weight),output,tokens,hidden,experts);
  ck(cudaGetLastError());
}

struct MoESession::Impl {
  enum class State { READY, QUARANTINED };
  State state = State::READY;
  MoEConfig c;
  uint64_t budget=0,headroom=0,used=0;
  int device=0;
  std::mutex mutex;
  struct Allocation { void* pointer; CudaAllocationLedger::Id id; };
  std::vector<Allocation> alloc_list;
  B *router=nullptr,*shared_gate_w=nullptr,*shared_gate_proj=nullptr,*shared_up_proj=nullptr,*shared_down_proj=nullptr;
  B *x_bf16=nullptr,*expert_gate_up_bf16=nullptr,*expert_down_bf16=nullptr;
  float *router_logits=nullptr,*routed_output=nullptr,*shared_output=nullptr,*final_output=nullptr;
  float *tmp_gate=nullptr,*tmp_up=nullptr,*tmp_scale=nullptr;
  struct CachedExpert {
    int32_t id = -1;
    uint64_t last_use = 0;
  };
  std::vector<CachedExpert> decode_cache;
  const bool report_cache = std::getenv("NEURX_QWEN_REPORT_CACHE") != nullptr;
  uint64_t cache_requests=0, cache_hits=0, cache_misses=0, cache_evictions=0;
  uint64_t cache_transfer_bytes=0, cache_load_ns=0;
  B *cached_gate_up=nullptr,*cached_down=nullptr;
  uint64_t cache_clock=0;
  int32_t* top_indices=nullptr;
  float *top_weights=nullptr,*first_down=nullptr;

  uintptr_t ledger_owner() const { return reinterpret_cast<uintptr_t>(this); }
  CudaAllocationLedger::Id alloc_id(void* p) const {
    for(const auto& a:alloc_list) if(a.pointer==p) return a.id;
    throw std::logic_error("MoE session allocation not enrolled");
  }

  Impl(const MoEConfig& config,uint64_t b,uint64_t h):c(config),budget(b),headroom(h){ck(cudaGetDevice(&device));}
  ~Impl(){ release_all(); }
  void release_all() noexcept {
    int previous=0;
    if(cudaGetDevice(&previous)!=cudaSuccess || cudaSetDevice(device)!=cudaSuccess) {
      for(const auto& a:alloc_list) try{cuda_allocation_ledger().quarantine(a.id,ledger_owner(),"MoE device selection failed");}catch(...){}
      return;
    }
    if(report_cache && !decode_cache.empty()) {
      const auto occupied=std::count_if(decode_cache.begin(),decode_cache.end(),
                                        [](const auto& entry){return entry.id>=0;});
      std::fprintf(stderr,"cache_stats slots=%zu occupied=%zu requests=%llu hits=%llu misses=%llu evictions=%llu h2d_bytes=%llu load_ns=%llu\n",
                   decode_cache.size(),size_t(occupied),(unsigned long long)cache_requests,
                   (unsigned long long)cache_hits,(unsigned long long)cache_misses,
                   (unsigned long long)cache_evictions,(unsigned long long)cache_transfer_bytes,
                   (unsigned long long)cache_load_ns);
    }
    for(const auto& a:alloc_list) {
      bool released=false;
      try{released=cuda_allocation_ledger().release(a.id,ledger_owner(),[&]{return cudaFree(a.pointer)==cudaSuccess;});}catch(...){}
      if(!released) try{cuda_allocation_ledger().quarantine(a.id,ledger_owner(),"MoE release denied or failed");}catch(...){}
    }
    cudaSetDevice(previous);
  }
  void same(){
    int d=0;ck(cudaGetDevice(&d));
    if(d!=device)throw std::runtime_error("session device mismatch");
  }
  template<class T>T* alloc(uint64_t count, bool optional=false){
    if(!count || count>std::numeric_limits<uint64_t>::max()/sizeof(T))throw std::invalid_argument("allocation overflow");
    uint64_t bytes=count*sizeof(T);
    size_t free=0,total=0;ck(cudaMemGetInfo(&free,&total));
    if (used>budget || bytes>budget-used || headroom>free || bytes>free-headroom) {
      if (optional) return nullptr;
      throw std::runtime_error("GPU memory admission rejected");
    }
    T* p=nullptr;
    const auto status = cudaMalloc(&p,bytes);
    if (optional && status == cudaErrorMemoryAllocation) { cudaGetLastError(); return nullptr; }
    ck(status);
    CudaAllocationLedger::Id id=0;
    try { id=cuda_allocation_ledger().register_allocation(reinterpret_cast<uintptr_t>(p),ledger_owner(),device,bytes,true); }
    catch (...) {
      if(optional){cudaFree(p);return nullptr;}
      throw std::runtime_error("MoE registration failed; allocation retained");
    }
    if(!id) {
      if(optional){cudaFree(p);return nullptr;}
      throw std::runtime_error("MoE registration denied; allocation retained");
    }
    try { alloc_list.push_back({p,id}); }
    catch (...) {
      try{cuda_allocation_ledger().quarantine(id,ledger_owner(),"MoE bookkeeping failed");}catch(...){}
      if(optional){return nullptr;}
      throw;
    }
    CudaResourceUse initial(cuda_allocation_ledger(),id,ledger_owner(),p,device,nullptr,false,CudaAllocationLedger::AccessMode::WRITE);
    initial.submit_scoped([](CudaScopedAccess&){});
    initial.complete();
    used+=bytes;return p;
  }
  B* upload_bf16(const std::vector<float>& values,uint64_t expected,const char* what){
    if(values.size()!=expected)throw std::invalid_argument(std::string("shape mismatch: ")+what);
    finite(values,what);
    auto* out=alloc<B>(expected);
    std::vector<B> host(expected);
    for(uint64_t i=0;i<expected;++i)host[i]=hb(values[i]);
    CudaResourceUse upload(cuda_allocation_ledger(),alloc_id(out),ledger_owner(),out,device,nullptr,false,CudaAllocationLedger::AccessMode::WRITE);
    upload.submit_scoped([&](CudaScopedAccess& access){access.launch([&](void* pointer,cudaStream_t){
      ck(cudaMemcpy(pointer,host.data(),expected*sizeof(B),cudaMemcpyHostToDevice));
    });});
    upload.complete();
    return out;
  }
  void upload_into(B* target,const std::vector<float>& values,uint64_t expected,const char* what){
    if(values.size()!=expected)throw std::invalid_argument(std::string("shape mismatch: ")+what);
    finite(values,what);
    std::vector<B> host(expected);
    for(uint64_t i=0;i<expected;++i)host[i]=hb(values[i]);
    ck(cudaMemcpy(target,host.data(),expected*sizeof(B),cudaMemcpyHostToDevice));
  }
  void upload_expert(B* gate_up, B* down, const ExpertWeights& weights,
                     size_t gate_count, size_t down_count) {
    if (!weights.gate_up_bits.empty() || !weights.down_bits.empty()) {
      if (!weights.gate_up.empty() || !weights.down.empty() ||
          weights.gate_up_bits.size()!=gate_count || weights.down_bits.size()!=down_count)
        throw std::invalid_argument("raw expert weight shape mismatch");
      ck(cudaMemcpy(gate_up,weights.gate_up_bits.data(),gate_count*sizeof(B),cudaMemcpyHostToDevice));
      ck(cudaMemcpy(down,weights.down_bits.data(),down_count*sizeof(B),cudaMemcpyHostToDevice));
    } else {
      upload_into(gate_up,weights.gate_up,gate_count,"expert gate_up");
      upload_into(down,weights.down,down_count,"expert down");
    }
  }
  std::pair<B*, B*> cache_expert(int32_t id,
                                const std::function<ExpertWeights(int32_t)>& loader,
                                size_t gate_count, size_t down_count) {
    auto slot = std::find_if(decode_cache.begin(), decode_cache.end(),
                             [id](const auto& entry) { return entry.id == id; });
    const bool hit = slot != decode_cache.end();
    if (report_cache) { ++cache_requests; if (hit) ++cache_hits; }
    if (!hit) {
      slot = std::min_element(decode_cache.begin(), decode_cache.end(),
                              [](const auto& a, const auto& b) { return a.last_use < b.last_use; });
    }
    const size_t index = slot - decode_cache.begin();
    B* gate_up = cached_gate_up + index * gate_count;
    B* down = cached_down + index * down_count;
    if (!hit) {
      const bool evicting = slot->id >= 0;
      const auto start = report_cache ? std::chrono::steady_clock::now() : std::chrono::steady_clock::time_point{};
      slot->id = -1;
      slot->last_use = 0;
      upload_expert(gate_up, down, loader(id), gate_count, down_count);
      slot->id = id;
      if (report_cache) {
        ++cache_misses;
        if (evicting) ++cache_evictions;
        cache_transfer_bytes += (gate_count + down_count) * sizeof(B);
        cache_load_ns += std::chrono::duration_cast<std::chrono::nanoseconds>(std::chrono::steady_clock::now() - start).count();
      }
    }
    slot->last_use = ++cache_clock;
    return {gate_up, down};
  }
  void read(const float* ptr,std::vector<float>& out,int n){
    out.resize(size_t(n));ck(cudaMemcpy(out.data(),ptr,size_t(n)*sizeof(float),cudaMemcpyDeviceToHost));
    finite(out,"result");
  }
  void read(const int32_t* ptr,std::vector<int32_t>& out,int n){
    out.resize(size_t(n));ck(cudaMemcpy(out.data(),ptr,size_t(n)*sizeof(int32_t),cudaMemcpyDeviceToHost));
  }
};

MoESession::MoESession(const MoEConfig& config,const MoEWeights& weights,uint64_t budget,uint64_t headroom){
  if(config.hidden<=0 || config.experts<=0 || config.top_k<=0 || config.top_k>config.experts || config.intermediate<=0 || config.shared_intermediate<=0 || config.max_tokens<0 ||
     config.decode_cache_entries<0 || config.decode_cache_entries>config.experts)
    throw std::invalid_argument("invalid MoE config");
  if(config.hidden>65536 || config.experts>4096 || config.intermediate>65536 || config.shared_intermediate>65536)
    throw std::invalid_argument("MoE dimension limit");
  if (uint64_t(config.max_tokens) * std::max(config.hidden,config.experts) >
      std::numeric_limits<int>::max() - 255)
    throw std::invalid_argument("MoE token workspace exceeds kernel index range");
  impl_=std::make_unique<Impl>(config,budget,headroom);
  auto& s=*impl_;
  s.router=s.upload_bf16(weights.router,uint64_t(config.experts)*config.hidden,"router");
  s.shared_gate_w=s.upload_bf16(weights.shared_gate,config.hidden,"shared_gate");
  s.shared_gate_proj=s.upload_bf16(weights.shared_gate_proj,uint64_t(config.shared_intermediate)*config.hidden,"shared_gate_proj");
  s.shared_up_proj=s.upload_bf16(weights.shared_up_proj,uint64_t(config.shared_intermediate)*config.hidden,"shared_up_proj");
  s.shared_down_proj=s.upload_bf16(weights.shared_down_proj,uint64_t(config.hidden)*config.shared_intermediate,"shared_down_proj");
  s.expert_gate_up_bf16=s.alloc<B>(uint64_t(2*config.intermediate)*config.hidden);
  s.expert_down_bf16=s.alloc<B>(uint64_t(config.hidden)*config.intermediate);
  s.tmp_gate=s.alloc<float>(std::max(config.intermediate,config.shared_intermediate));
  s.tmp_up=s.alloc<float>(std::max(config.intermediate,config.shared_intermediate));
  s.tmp_scale=s.alloc<float>(1);
  if (config.max_tokens) {
    const uint64_t hidden_values = uint64_t(config.max_tokens) * config.hidden;
    const uint64_t route_count = uint64_t(config.max_tokens) * config.top_k;
    s.x_bf16=s.alloc<B>(hidden_values);
    s.router_logits=s.alloc<float>(uint64_t(config.max_tokens) * config.experts);
    s.top_indices=s.alloc<int32_t>(route_count);
    s.top_weights=s.alloc<float>(route_count);
    s.first_down=s.alloc<float>(config.hidden);
    s.routed_output=s.alloc<float>(hidden_values);
    s.shared_output=s.alloc<float>(hidden_values);
    s.final_output=s.alloc<float>(hidden_values);
  }
  if (config.decode_cache_entries && !try_enable_decode_cache(config.decode_cache_entries))
    throw std::runtime_error("decode expert cache failed GPU memory admission");
#ifdef NEURX_TEST_FAILURE_INJECTION
  phase514411_moe_owner=reinterpret_cast<uintptr_t>(&s);
  phase514411_moe_allocs.clear();
  for(const auto& a:s.alloc_list)phase514411_moe_allocs.push_back(a.pointer);
#endif
}
// ~MoESession: release_all() now correctly handles quarantined sessions without
// leaking the Impl; raw cudaFree is never called on QUARANTINED allocations.
MoESession::~MoESession() = default;
uint64_t MoESession::allocated_bytes() const {
  std::lock_guard<std::mutex> lock(impl_->mutex);
  return impl_->used;
}
size_t MoESession::decode_cache_slots() const {
  std::lock_guard<std::mutex> lock(impl_->mutex);
  return impl_->decode_cache.size();
}

bool MoESession::try_enable_decode_cache(int entries) {
  auto& s = *impl_;
  std::lock_guard<std::mutex> lock(s.mutex);
  if (s.state != Impl::State::READY) throw std::runtime_error("quarantined MoE session");
  s.same();
  if (!s.c.immutable_experts || entries < s.c.top_k || entries > s.c.experts)
    throw std::invalid_argument("invalid immutable expert cache configuration");
  if (!s.decode_cache.empty()) throw std::logic_error("decode expert cache already enabled");
  std::vector<Impl::CachedExpert> slots(entries);
  const uint64_t elements = uint64_t(entries) * s.c.intermediate * s.c.hidden;
  // One allocation makes admission atomic for this layer.
  B* storage = s.alloc<B>(3*elements, true);
  if (!storage) return false;
  s.cached_gate_up = storage;
  s.cached_down = storage + 2*elements;
  s.decode_cache = std::move(slots);
  return true;
}

MoETrace MoESession::forward(const std::vector<float>& input,const std::function<ExpertWeights(int32_t)>& expert_loader,bool collect_trace){
  auto& s=*impl_;std::lock_guard<std::mutex> lock(s.mutex);
  for(const auto& a:s.alloc_list)
    if(cuda_allocation_ledger().state(a.id)==CudaAllocationLedger::State::QUARANTINED)
      throw std::runtime_error("quarantined MoE session");
  s.same();
  const auto& c=s.c;
  if(input.empty() || input.size()%size_t(c.hidden))throw std::invalid_argument("input shape mismatch");
  const size_t rows=input.size()/size_t(c.hidden);
  if ((c.max_tokens && rows>size_t(c.max_tokens)) ||
      rows>size_t(std::numeric_limits<int>::max()-255)/std::max(c.hidden,c.experts))
    throw std::invalid_argument("MoE token count exceeds workspace limit");
  int tokens=static_cast<int>(rows);
  finite(input,"input");
  std::vector<std::pair<void*, size_t>> tmp;
  auto dalloc=[&](size_t bytes)->void* {
    void* p=s.alloc<unsigned char>(bytes);
    tmp.emplace_back(p, bytes);
    return p;
  };
  auto cleanup=[&](){
    for (const auto& item:tmp) {
      for(auto it=s.alloc_list.begin();it!=s.alloc_list.end();++it) {
        if(it->pointer==item.first) {
          bool released=false;
          try{released=cuda_allocation_ledger().release(it->id,s.ledger_owner(),[&]{return cudaFree(it->pointer)==cudaSuccess;});}catch(...){}
          if(!released) try{cuda_allocation_ledger().quarantine(it->id,s.ledger_owner(),"MoE transient cleanup failed");}catch(...){}
          s.alloc_list.erase(it);
          break;
        }
      }
      s.used-=item.second;
    }
    tmp.clear();
  };
  MoETrace trace;
  try{
  auto* top_indices=s.top_indices;
  auto* top_weights=s.top_weights;
  auto* first_down=collect_trace ? s.first_down : nullptr;
  if (!c.max_tokens) {
    s.x_bf16=static_cast<B*>(dalloc(input.size()*sizeof(B)));
    s.router_logits=static_cast<float*>(dalloc(size_t(tokens)*c.experts*sizeof(float)));
    top_indices=static_cast<int32_t*>(dalloc(size_t(tokens)*c.top_k*sizeof(int32_t)));
    top_weights=static_cast<float*>(dalloc(size_t(tokens)*c.top_k*sizeof(float)));
    first_down=collect_trace ? static_cast<float*>(dalloc(size_t(c.hidden)*sizeof(float))) : nullptr;
    s.routed_output=static_cast<float*>(dalloc(size_t(tokens)*c.hidden*sizeof(float)));
    s.shared_output=static_cast<float*>(dalloc(size_t(tokens)*c.hidden*sizeof(float)));
    s.final_output=static_cast<float*>(dalloc(size_t(tokens)*c.hidden*sizeof(float)));
  }
  check_attention_cancellation();
  using Mode=CudaAllocationLedger::AccessMode;
  using Request=CudaResourceTransaction::Request;
  std::vector<Request> req;
  req.reserve(s.alloc_list.size());
  for(const auto& a:s.alloc_list)req.push_back({a.id,s.ledger_owner(),a.pointer,Mode::WRITE});
  CudaResourceTransaction tx(cuda_allocation_ledger(),s.device,nullptr,req);
  check_attention_cancellation();
  authorize_attention_submission();
  tx.submit([&](CudaScopedGroupAccess& access){access.launch([&](void* const*,cudaStream_t){
  std::vector<B> xh(input.size());
  for(size_t i=0;i<input.size();++i)xh[i]=hb(input[i]);
  ck(cudaMemcpy(s.x_bf16,xh.data(),xh.size()*sizeof(B),cudaMemcpyHostToDevice));
  clear<<<blocks(tokens*c.hidden),256>>>(s.routed_output,tokens*c.hidden);
  clear<<<blocks(tokens*c.hidden),256>>>(s.shared_output,tokens*c.hidden);
  clear<<<blocks(tokens*c.hidden),256>>>(s.final_output,tokens*c.hidden);
  linear_router<<<blocks(tokens*c.experts),256>>>(s.x_bf16,s.router,s.router_logits,tokens,c.hidden,c.experts);
  if(c.round_intermediates)
    bf16_round_inplace<<<blocks(tokens*c.experts),256>>>(s.router_logits,tokens*c.experts);
  ck(cudaGetLastError());

  std::vector<float> host_logits(size_t(tokens)*c.experts);
  ck(cudaMemcpy(host_logits.data(),s.router_logits,host_logits.size()*sizeof(float),cudaMemcpyDeviceToHost));
  std::vector<int32_t> host_indices(size_t(tokens)*c.top_k);
  std::vector<float> host_weights(size_t(tokens)*c.top_k);
  std::vector<float> host_probs(size_t(tokens)*c.experts);
  for(int t=0;t<tokens;++t){
    auto* log=&host_logits[size_t(t)*c.experts];
    auto* probs=&host_probs[size_t(t)*c.experts];
    float max_v=*std::max_element(log,log+c.experts);
    double den=0;
    for(int e=0;e<c.experts;++e){double v=std::exp(double(log[e]-max_v));probs[e]=float(v);den+=v;}
    if(!(den>0) || !std::isfinite(den))throw std::runtime_error("router softmax failed");
    for(int e=0;e<c.experts;++e)probs[e]=float(double(probs[e])/den);
    std::vector<int32_t> ord(c.experts);
    for(int e=0;e<c.experts;++e)ord[e]=e;
    std::partial_sort(ord.begin(),ord.begin()+c.top_k,ord.end(),[&](int32_t a,int32_t b){
      if(probs[a]==probs[b])return a<b;
      return probs[a]>probs[b];
    });
    float sum=0;
    for(int k=0;k<c.top_k;++k)sum+=probs[ord[k]];
    if(!(sum>0) || !std::isfinite(sum))throw std::runtime_error("router topk normalization failed");
    for(int k=0;k<c.top_k;++k){
      host_indices[size_t(t)*c.top_k+k]=ord[k];
      const float weight=probs[ord[k]]/sum;
      host_weights[size_t(t)*c.top_k+k]=c.round_intermediates ? __bfloat162float(hb(weight)) : weight;
    }
  }
  ck(cudaMemcpy(top_indices,host_indices.data(),host_indices.size()*sizeof(int32_t),cudaMemcpyHostToDevice));
  ck(cudaMemcpy(top_weights,host_weights.data(),host_weights.size()*sizeof(float),cudaMemcpyHostToDevice));
  struct Route {
    int token;
    int rank;
    int32_t expert;
    float weight;
  };
  std::vector<Route> routes;
  routes.reserve(host_indices.size());
  for(int t=0;t<tokens;++t){
    const B* x_token=s.x_bf16+size_t(t)*c.hidden;
    float* shared=s.shared_output+size_t(t)*c.hidden;
    shared_gate_up<<<blocks(c.shared_intermediate),256>>>(x_token,s.shared_gate_proj,s.shared_up_proj,s.tmp_gate,s.tmp_up,c.hidden,c.shared_intermediate,c.round_intermediates);
    shared_down<<<blocks(c.hidden),256>>>(s.tmp_gate,s.tmp_up,s.shared_down_proj,shared,c.hidden,c.shared_intermediate,c.round_intermediates);
    shared_gate_scalar<<<1,1>>>(x_token,s.shared_gate_w,s.tmp_scale,c.hidden,c.round_intermediates);
    if(collect_trace && t==0){
      s.read(s.tmp_gate,trace.first_shared_pre_gate,c.shared_intermediate);
      s.read(s.tmp_up,trace.first_shared_up,c.shared_intermediate);
      s.read(s.tmp_scale,trace.first_shared_gate,1);
      s.read(shared,trace.first_shared_down,c.hidden);
    }
    scale_vec<<<blocks(c.hidden),256>>>(shared,s.tmp_scale,c.hidden,c.round_intermediates);
    std::vector<int> slots(c.top_k);
    for(int k=0;k<c.top_k;++k)slots[k]=k;
    if(c.round_intermediates)
      std::sort(slots.begin(),slots.end(),[&](int a,int b){
        return host_indices[size_t(t)*c.top_k+a]<host_indices[size_t(t)*c.top_k+b];
      });
    for (const int k : slots) {
      const size_t route = size_t(t)*c.top_k+k;
      routes.push_back({t, k, host_indices[route], host_weights[route]});
    }
  }
  const bool group_prefill = !collect_trace && c.immutable_experts && c.round_intermediates && tokens > 1;
  if (group_prefill) {
    // Each token still accumulates its expert contributions by ascending ID.
    std::stable_sort(routes.begin(), routes.end(), [](const Route& a, const Route& b) {
      return a.expert < b.expert;
    });
  }
  const size_t gate_count = size_t(2*c.intermediate)*c.hidden;
  const size_t down_count = size_t(c.hidden)*c.intermediate;
  const bool use_cache = !collect_trace && !s.decode_cache.empty();
  const auto last_row_experts = host_indices.cend() - c.top_k;
  int32_t loaded_expert = -1;
  B* gate_up = s.expert_gate_up_bf16;
  B* down = s.expert_down_bf16;
  for (const auto& route : routes) {
    const B* x_token = s.x_bf16+size_t(route.token)*c.hidden;
    float* routed = s.routed_output + size_t(route.token)*c.hidden;
    if (!group_prefill || route.expert != loaded_expert) {
      // The final row's groups can upload directly to the existing decode cache.
      if (use_cache && (tokens == 1 ||
                        (group_prefill && std::find(last_row_experts, host_indices.cend(),
                                                    route.expert) != host_indices.cend()))) {
        const auto [cached_gate_up, cached_down] =
            s.cache_expert(route.expert, expert_loader, gate_count, down_count);
        gate_up = cached_gate_up;
        down = cached_down;
      } else {
        gate_up = s.expert_gate_up_bf16;
        down = s.expert_down_bf16;
        s.upload_expert(gate_up, down, expert_loader(route.expert), gate_count, down_count);
      }
      loaded_expert = route.expert;
    }
    expert_gate_up<<<blocks(c.intermediate),256>>>(x_token,gate_up,s.tmp_gate,s.tmp_up,c.hidden,c.intermediate,c.round_intermediates);
    if(collect_trace && route.token==0 && route.rank==0){
      clear<<<blocks(c.hidden),256>>>(first_down,c.hidden);
      expert_down_accum<<<blocks(c.hidden),256>>>(s.tmp_gate,s.tmp_up,down,1.f,first_down,c.hidden,c.intermediate,c.round_intermediates);
      s.read(s.tmp_gate,trace.first_expert_gate,c.intermediate);
      s.read(s.tmp_up,trace.first_expert_up,c.intermediate);
      trace.first_expert_silu.resize(size_t(c.intermediate));
      for(size_t i=0;i<trace.first_expert_silu.size();++i)trace.first_expert_silu[i]=silu(trace.first_expert_gate[i]);
      s.read(first_down,trace.first_expert_down,c.hidden);
    }
    expert_down_accum<<<blocks(c.hidden),256>>>(s.tmp_gate,s.tmp_up,down,route.weight,routed,c.hidden,c.intermediate,c.round_intermediates);
  }
  for (int t = 0; t < tokens; ++t) {
    float* routed = s.routed_output + size_t(t)*c.hidden;
    float* shared = s.shared_output + size_t(t)*c.hidden;
    add<<<blocks(c.hidden),256>>>(s.final_output+size_t(t)*c.hidden,routed,c.hidden);
    add<<<blocks(c.hidden),256>>>(s.final_output+size_t(t)*c.hidden,shared,c.hidden);
    bf16_round_inplace<<<blocks(c.experts),256>>>(s.router_logits+size_t(t)*c.experts,c.experts);
    bf16_round_inplace<<<blocks(c.top_k),256>>>(top_weights+size_t(t)*c.top_k,c.top_k);
    bf16_round_inplace<<<blocks(c.hidden),256>>>(routed,c.hidden);
    bf16_round_inplace<<<blocks(c.hidden),256>>>(shared,c.hidden);
    bf16_round_inplace<<<blocks(c.hidden),256>>>(s.final_output+size_t(t)*c.hidden,c.hidden);
  }
  ck(cudaDeviceSynchronize());
#ifdef NEURX_TEST_FAILURE_INJECTION
  if (std::getenv("NEURX_TEST_MOE_SYNC_FAILURE"))
    throw std::runtime_error("injected MoE synchronization failure after real sync");
#endif
  if (collect_trace) {
    s.read(s.router_logits,trace.router_logits,tokens*c.experts);
    s.read(top_indices,trace.top_indices,tokens*c.top_k);
    s.read(top_weights,trace.top_weights,tokens*c.top_k);
    s.read(s.routed_output,trace.routed_output,tokens*c.hidden);
    s.read(s.shared_output,trace.shared_output,tokens*c.hidden);
  }
  s.read(s.final_output,trace.output,tokens*c.hidden);
  }); }); // end tx.submit lambda
  tx.complete();
  cleanup();
  return trace;
  }catch(...){
    s.state=Impl::State::QUARANTINED;
    throw;
  }
}
}

