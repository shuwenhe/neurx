#include "hybrid_deltanet_cuda.h"
#include "gated_deltanet_kernels.cuh"
#include "cuda_resource_use.cuh"
#include "attention_cancellation.h"
#include <cuda_runtime.h>
#include <climits>
#include <cmath>
#include <limits>
#include <mutex>
#include <stdexcept>
namespace neurx::cuda::hybrid {
#ifdef NEURX_TEST_FAILURE_INJECTION
static uintptr_t phase514410_deltanet_owner = 0;
static std::vector<void*> phase514410_deltanet_allocs;
uintptr_t neurx_test_last_deltanet_ledger_owner() { return phase514410_deltanet_owner; }
void* neurx_test_last_deltanet_allocation(int i) {
  return i>=0 && i<int(phase514410_deltanet_allocs.size()) ? phase514410_deltanet_allocs[i] : nullptr;
}
int neurx_test_deltanet_allocation_count() { return int(phase514410_deltanet_allocs.size()); }
#endif
namespace {
void check(cudaError_t error) {
  if(error!=cudaSuccess)throw std::runtime_error(cudaGetErrorString(error));
}
uint64_t multiply(uint64_t a,uint64_t b) {
  if(b&&a>std::numeric_limits<uint64_t>::max()/b)throw std::invalid_argument("size overflow");
  return a*b;
}
void finite(const std::vector<float>& values) {
  for(float x:values)if(!std::isfinite(x))throw std::invalid_argument("nonfinite tensor");
}
int blocks(int count){return (count+255)/256;}
}
struct DeltaNetSession::Impl {
  DeltaConfig c;
  uint64_t budget,headroom,used=0;
  int device=0,past=0,kw=0,vw=0,raw=0,state_count=0,history_count=0;
  bool valid=false;
  std::mutex mutex;
  struct Allocation { float* pointer; CudaAllocationLedger::Id id; };
  std::vector<Allocation> alloc_list;
  float *wqkv=nullptr,*wz=nullptr,*wa=nullptr,*wb=nullptr,*wc=nullptr;
  float *alog=nullptr,*dt=nullptr,*norm=nullptr,*wo=nullptr;
  float *state=nullptr,*history=nullptr,*x=nullptr,*raw_values=nullptr,*zs=nullptr;
  float *as=nullptr,*bs=nullptr,*output=nullptr,*activated=nullptr,*q=nullptr,*k=nullptr;
  float *core=nullptr,*gated=nullptr,*beta=nullptr,*decay=nullptr;
  uintptr_t ledger_owner() const { return reinterpret_cast<uintptr_t>(this); }
  CudaAllocationLedger::Id alloc_id(float* p) const {
    for(const auto& a:alloc_list)if(a.pointer==p)return a.id;
    throw std::logic_error("deltanet allocation not enrolled");
  }
  Impl(const DeltaConfig& config,uint64_t b,uint64_t h):c(config),budget(b),headroom(h) {
    check(cudaGetDevice(&device));
  }
  ~Impl() { release_all(); }
  void release_all() noexcept {
    int previous=0;
    if(cudaGetDevice(&previous)!=cudaSuccess || cudaSetDevice(device)!=cudaSuccess) {
      for(const auto& a:alloc_list) try { cuda_allocation_ledger().quarantine(a.id,ledger_owner(),"deltanet device selection failed"); } catch(...) {}
      return;
    }
    for(const auto& a:alloc_list) {
      bool released=false;
      try { released=cuda_allocation_ledger().release(a.id,ledger_owner(),[&]{return cudaFree(a.pointer)==cudaSuccess;}); }
      catch(...) {}
      if(!released) try { cuda_allocation_ledger().quarantine(a.id,ledger_owner(),"deltanet release denied or failed"); } catch(...) {}
    }
    cudaSetDevice(previous);
  }
  float* allocate(uint64_t count) {
    uint64_t bytes=multiply(count,sizeof(float));
    size_t free=0,total=0;check(cudaMemGetInfo(&free,&total));
    if(bytes>budget-used||headroom>free||bytes>free-headroom)
      throw std::runtime_error("GPU memory admission rejected");
    float* p=nullptr;check(cudaMalloc(&p,bytes));
    CudaAllocationLedger::Id id=0;
    try { id=cuda_allocation_ledger().register_allocation(reinterpret_cast<uintptr_t>(p),ledger_owner(),device,bytes,true); }
    catch(...) { throw std::runtime_error("deltanet registration failed; allocation retained"); }
    if(!id) throw std::runtime_error("deltanet registration denied; allocation retained");
    try { alloc_list.push_back({p,id}); }
    catch(...) { try { cuda_allocation_ledger().quarantine(id,ledger_owner(),"deltanet bookkeeping failed"); } catch(...) {} throw; }
    // Post-cudaMalloc headroom re-check.
    check(cudaMemGetInfo(&free,&total));
    if(free<headroom) {
      try { cuda_allocation_ledger().quarantine(id,ledger_owner(),"GPU headroom admission rejected after alloc"); } catch(...) {}
      alloc_list.pop_back(); // The quarantined id is now detached; raw p is leaked intentionally.
      throw std::runtime_error("GPU headroom admission rejected");
    }
    CudaResourceUse initial(cuda_allocation_ledger(),id,ledger_owner(),p,device,nullptr,false,CudaAllocationLedger::AccessMode::WRITE);
    initial.submit_scoped([](CudaScopedAccess&){});
    initial.complete();
    used+=bytes;return p;
  }
  float* weight(const std::vector<float>& values,uint64_t count) {
    if(values.size()!=count)throw std::invalid_argument("weight shape mismatch");
    finite(values);
    float* p=allocate(count);
    CudaResourceUse upload(cuda_allocation_ledger(),alloc_id(p),ledger_owner(),p,device,nullptr,false,CudaAllocationLedger::AccessMode::WRITE);
    upload.submit_scoped([&](CudaScopedAccess& access) {
      access.launch([&](void* pointer,cudaStream_t) {
        check(cudaMemcpy(pointer,values.data(),count*sizeof(float),cudaMemcpyHostToDevice));
      });
    });
    upload.complete();
    return p;
  }
  void same_device() {
    int current=0;check(cudaGetDevice(&current));
    if(current!=device)throw std::runtime_error("session device mismatch");
  }
  void append(std::vector<float>& target,const float* source,int count) {
    size_t start=target.size();target.resize(start+count);
    check(cudaMemcpy(target.data()+start,source,count*sizeof(float),cudaMemcpyDeviceToHost));
    for(size_t i=start;i<target.size();++i)
      if(!std::isfinite(target[i]))throw std::runtime_error("nonfinite execution result");
  }
};
DeltaNetSession::DeltaNetSession(const DeltaConfig& c,const DeltaWeights& w,
                               uint64_t budget,uint64_t headroom) {
  if(c.hidden<=0||c.key_heads<=0||c.value_heads<=0||c.key_dim<=0||c.value_dim<=0||
     c.value_heads%c.key_heads||c.conv_kernel<=0||c.context<=0||c.max_chunk<=0||
     c.max_chunk>c.context||!std::isfinite(c.epsilon)||!std::isfinite(float(c.epsilon))||
     float(c.epsilon)<=0)throw std::invalid_argument("invalid deltanet config");
  uint64_t kw=multiply(c.key_heads,c.key_dim),vw=multiply(c.value_heads,c.value_dim);
  uint64_t raw=2*kw+vw,sc=multiply(multiply(c.value_heads,c.key_dim),c.value_dim);
  uint64_t hc=multiply(raw,c.conv_kernel);
  for(uint64_t n:{raw,kw,vw,sc,hc,multiply(raw,c.hidden),multiply(vw,c.hidden),
      multiply(c.value_heads,c.hidden),multiply(c.max_chunk,raw),multiply(c.max_chunk,vw),
      multiply(c.max_chunk,c.value_heads),multiply(c.max_chunk,c.hidden)})
    if(n>INT_MAX-256)throw std::invalid_argument("deltanet span exceeds int kernel limit");
  impl_=std::make_unique<Impl>(c,budget,headroom);auto& s=*impl_;
  s.kw=int(kw);s.vw=int(vw);s.raw=int(raw);s.state_count=int(sc);s.history_count=int(hc);
  s.wqkv=s.weight(w.qkv,multiply(raw,c.hidden));s.wz=s.weight(w.z,multiply(vw,c.hidden));
  s.wa=s.weight(w.a,multiply(c.value_heads,c.hidden));s.wb=s.weight(w.b,multiply(c.value_heads,c.hidden));
  s.wc=s.weight(w.conv,hc);s.alog=s.weight(w.alog,c.value_heads);s.dt=s.weight(w.dt,c.value_heads);
  s.norm=s.weight(w.norm,c.value_dim);s.wo=s.weight(w.out,multiply(c.hidden,vw));
  s.state=s.allocate(sc);s.history=s.allocate(hc);
  s.x=s.allocate(multiply(c.max_chunk,c.hidden));s.raw_values=s.allocate(multiply(c.max_chunk,raw));
  s.zs=s.allocate(multiply(c.max_chunk,vw));s.as=s.allocate(multiply(c.max_chunk,c.value_heads));
  s.bs=s.allocate(multiply(c.max_chunk,c.value_heads));s.output=s.allocate(multiply(c.max_chunk,c.hidden));
  s.activated=s.allocate(raw);s.q=s.allocate(kw);s.k=s.allocate(kw);
  s.core=s.allocate(vw);s.gated=s.allocate(vw);s.beta=s.allocate(c.value_heads);s.decay=s.allocate(c.value_heads);
#ifdef NEURX_TEST_FAILURE_INJECTION
  phase514410_deltanet_owner=reinterpret_cast<uintptr_t>(&s);
  phase514410_deltanet_allocs.clear();
  for(const auto& a:s.alloc_list)phase514410_deltanet_allocs.push_back(a.pointer);
#endif
  reset();
}
DeltaNetSession::~DeltaNetSession()=default;
int DeltaNetSession::length()const {
  std::lock_guard<std::mutex> lock(impl_->mutex);return impl_->past;
}
uint64_t DeltaNetSession::allocated_bytes()const{return impl_->used;}
void DeltaNetSession::reset(const std::vector<float>& state,const std::vector<float>& history) {
  auto& s=*impl_;std::lock_guard<std::mutex> lock(s.mutex);s.same_device();
  if((!state.empty()&&state.size()!=size_t(s.state_count))||
     (!history.empty()&&history.size()!=size_t(s.history_count)))throw std::invalid_argument("initial state/history shape mismatch");
  for(const auto& a:s.alloc_list)
    if(cuda_allocation_ledger().state(a.id)==CudaAllocationLedger::State::QUARANTINED)
      throw std::runtime_error("quarantined deltanet session cannot reset");
  finite(state);finite(history);s.valid=false;
  using Mode=CudaAllocationLedger::AccessMode;
  using Request=CudaResourceTransaction::Request;
  std::vector<Request> req;
  req.push_back({s.alloc_id(s.state),s.ledger_owner(),s.state,Mode::WRITE});
  req.push_back({s.alloc_id(s.history),s.ledger_owner(),s.history,Mode::WRITE});
  CudaResourceTransaction tx(cuda_allocation_ledger(),s.device,nullptr,req);
  tx.submit([&](CudaScopedGroupAccess& access) { access.launch([&](void* const* p,cudaStream_t) {
    if(state.empty())check(cudaMemset(p[0],0,s.state_count*sizeof(float)));
    else check(cudaMemcpy(p[0],state.data(),state.size()*sizeof(float),cudaMemcpyHostToDevice));
    if(history.empty())check(cudaMemset(p[1],0,s.history_count*sizeof(float)));
    else check(cudaMemcpy(p[1],history.data(),history.size()*sizeof(float),cudaMemcpyHostToDevice));
    check(cudaDeviceSynchronize());
  }); });
  tx.complete();
  s.past=0;s.valid=true;
}
DeltaTrace DeltaNetSession::forward(const std::vector<float>& input,int position,bool trace) {
  auto& s=*impl_;std::lock_guard<std::mutex> lock(s.mutex);s.same_device();const auto& c=s.c;
  if(!s.valid)throw std::runtime_error("invalid session: reset required");
  if(input.empty()||input.size()%c.hidden)throw std::invalid_argument("input shape mismatch");
  uint64_t count=input.size()/c.hidden;
  if(position!=s.past||count>uint64_t(c.max_chunk)||count>uint64_t(c.context-s.past))
    throw std::invalid_argument("position/chunk/context mismatch");
  uint64_t trace_per=uint64_t(c.hidden)+s.vw+s.state_count+s.history_count+2ULL*s.kw+2ULL*c.value_heads;
  if(trace&&multiply(multiply(count,trace_per),sizeof(float))>(64ULL<<20))
    throw std::invalid_argument("trace exceeds 64MiB host budget");
  finite(input);int rows=int(count);DeltaTrace result;
  try {
    result.output.reserve(input.size());
    if(trace) {
      result.core.reserve(multiply(count,s.vw));
      result.state.reserve(multiply(count,s.state_count));
      result.history.reserve(multiply(count,s.history_count));
      result.q.reserve(multiply(count,s.kw));result.k.reserve(multiply(count,s.kw));
      result.beta.reserve(multiply(count,c.value_heads));
      result.decay.reserve(multiply(count,c.value_heads));
      uint64_t capacity=result.output.capacity()+result.core.capacity()+result.state.capacity()+
          result.history.capacity()+result.q.capacity()+result.k.capacity()+
          result.beta.capacity()+result.decay.capacity();
      if(multiply(capacity,sizeof(float))>(64ULL<<20))
        throw std::runtime_error("trace capacity exceeds 64MiB host budget");
    }
    check_attention_cancellation();
    using Mode=CudaAllocationLedger::AccessMode;
    using Request=CudaResourceTransaction::Request;
    std::vector<Request> req;
    req.reserve(s.alloc_list.size());
    for(const auto& a:s.alloc_list)
      req.push_back({a.id,s.ledger_owner(),a.pointer,Mode::WRITE});
    CudaResourceTransaction transaction(cuda_allocation_ledger(),s.device,nullptr,req);
    check_attention_cancellation();
    authorize_attention_submission();
    transaction.submit([&](CudaScopedGroupAccess& access) { access.launch([&](void* const*,cudaStream_t) {
      check(cudaMemcpy(s.x,input.data(),input.size()*sizeof(float),cudaMemcpyHostToDevice));
      delta_kernels::project<<<blocks(rows*s.raw),256>>>(s.x,s.wqkv,s.raw_values,rows,c.hidden,s.raw);
      delta_kernels::project<<<blocks(rows*s.vw),256>>>(s.x,s.wz,s.zs,rows,c.hidden,s.vw);
      delta_kernels::project<<<blocks(rows*c.value_heads),256>>>(s.x,s.wa,s.as,rows,c.hidden,c.value_heads);
      delta_kernels::project<<<blocks(rows*c.value_heads),256>>>(s.x,s.wb,s.bs,rows,c.hidden,c.value_heads);
      check(cudaGetLastError());
      for(int t=0;t<rows;++t) {
        delta_kernels::causal_conv<<<blocks(s.raw),256>>>(s.raw_values+t*s.raw,s.wc,s.history,s.activated,s.raw,c.conv_kernel);
        delta_kernels::normalize_qk<<<blocks(c.key_heads),256>>>(s.activated,s.q,s.k,c.key_heads,c.key_dim);
        delta_kernels::gates<<<blocks(c.value_heads),256>>>(s.as+t*c.value_heads,s.bs+t*c.value_heads,s.alog,s.dt,s.beta,s.decay,c.value_heads);
        delta_kernels::recurrence<<<blocks(s.vw),256>>>(s.q,s.k,s.activated,s.beta,s.decay,s.state,s.core,c.key_heads,c.value_heads,c.key_dim,c.value_dim);
        delta_kernels::norm_gate<<<blocks(c.value_heads),256>>>(s.core,s.zs+t*s.vw,s.norm,s.gated,c.value_heads,c.value_dim,float(c.epsilon));
        delta_kernels::project<<<blocks(c.hidden),256>>>(s.gated,s.wo,s.output+t*c.hidden,1,s.vw,c.hidden);
        check(cudaGetLastError());
        if(trace) {
          s.append(result.core,s.core,s.vw);s.append(result.state,s.state,s.state_count);
          s.append(result.history,s.history,s.history_count);s.append(result.q,s.q,s.kw);s.append(result.k,s.k,s.kw);
          s.append(result.beta,s.beta,c.value_heads);s.append(result.decay,s.decay,c.value_heads);
        }
      }
      check(cudaDeviceSynchronize());s.append(result.output,s.output,rows*c.hidden);
    }); });
    transaction.complete();
    s.past+=rows;return result;
  }catch(...){s.valid=false;throw;}
}
}
