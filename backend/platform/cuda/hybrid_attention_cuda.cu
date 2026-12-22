#include "hybrid_attention_cuda.h"
#include "gated_attention_kernels.cuh"
#include "qwen35_mrope.cuh"
#include "cuda_resource_use.cuh"
#include "retain_on_cuda_failure.h"
#include "../../../src/serving/native/resource_ledger.h"
#include <cuda_runtime.h>
#include <cmath>
#include <climits>
#include <limits>
#include <mutex>
#include <memory>
#include <stdexcept>
#include <string>
#include <algorithm>
#include <cstdio>
#ifdef NEURX_TEST_FAILURE_INJECTION
#include <cstdlib>
#endif
namespace neurx::cuda::hybrid {
#ifdef NEURX_TEST_FAILURE_INJECTION
static void* phase57_last_positions = nullptr;
static void* phase512_last_constructor_allocation = nullptr;
void* neurx_test_last_attention_positions() { return phase57_last_positions; }
void* neurx_test_last_attention_constructor_allocation() { return phase512_last_constructor_allocation; }
#endif
namespace {
struct CudaFailure : std::runtime_error { using std::runtime_error::runtime_error; };
void check(cudaError_t e){if(e!=cudaSuccess)throw CudaFailure(cudaGetErrorString(e));}
uint64_t mul(uint64_t a,uint64_t b){if(b&&a>std::numeric_limits<uint64_t>::max()/b)throw std::invalid_argument("size overflow");return a*b;}
void finite(const std::vector<float>& v){for(float x:v)if(!std::isfinite(x))throw std::invalid_argument("nonfinite tensor");}
int blocks(int n){return (n+255)/256;}
}
struct FullAttentionSession::Impl {
  enum class State { READY, RESET_REQUIRED, QUARANTINED };
  AttentionConfig c;uint64_t budget,headroom,used=0;int past=0;State state=State::READY;
  int device=0;std::mutex mutex;std::vector<float*> allocations;
  float *wq=nullptr,*wk=nullptr,*wv=nullptr,*wo=nullptr,*qn=nullptr,*kn=nullptr;
  float *x=nullptr,*qg=nullptr,*q=nullptr,*gate=nullptr,*k=nullptr,*v=nullptr,*att=nullptr,*out=nullptr,*keys=nullptr,*values=nullptr;
  Impl(AttentionConfig config,uint64_t b,uint64_t h):c(config),budget(b),headroom(h){check(cudaGetDevice(&device));}
  ~Impl(){int previous=0;cudaGetDevice(&previous);cudaSetDevice(device);for(auto p:allocations)cudaFree(p);cudaSetDevice(previous);}
  float* alloc(uint64_t count){
    uint64_t bytes=mul(count,sizeof(float));size_t free=0,total=0;check(cudaMemGetInfo(&free,&total));
    if(bytes>budget-used||headroom>free||bytes>free-headroom)throw std::runtime_error("GPU memory admission rejected");
    float* p=nullptr;check(cudaMalloc(&p,bytes));
    try{allocations.push_back(p);}catch(...){cudaFree(p);throw;}
    used+=bytes;return p;
  }
  float* weight(const std::vector<float>& v,uint64_t n){
    if(v.size()!=n)throw std::invalid_argument("weight shape mismatch");finite(v);auto p=alloc(n);
    check(cudaMemcpy(p,v.data(),n*sizeof(float),cudaMemcpyHostToDevice));
#ifdef NEURX_TEST_FAILURE_INJECTION
    if (std::getenv("NEURX_TEST_ATTENTION_CONSTRUCTOR_CUDA_FAILURE")) {
      phase512_last_constructor_allocation = p;
      throw CudaFailure("injected CUDA failure after weight upload");
    }
#endif
    return p;
  }
  std::vector<float> read(float* p,int n){std::vector<float> v(n);check(cudaMemcpy(v.data(),p,n*sizeof(float),cudaMemcpyDeviceToHost));finite(v);return v;}
  void same_device(){int current=0;check(cudaGetDevice(&current));if(current!=device)throw std::runtime_error("session device mismatch");}
};
FullAttentionSession::FullAttentionSession(const AttentionConfig& c,const AttentionWeights& w,uint64_t budget,uint64_t headroom){
  if(c.hidden<=0||c.query_heads<=0||c.kv_heads<=0||c.head_dim<=0||c.rotary_dim<=0||
     c.rotary_dim>c.head_dim||c.rotary_dim%2||c.query_heads%c.kv_heads||c.context<=0||
     c.max_chunk<=0||c.max_chunk>c.context||!std::isfinite(c.theta)||c.theta<=0||
     !std::isfinite(c.epsilon)||c.epsilon<=0||
     !std::isfinite(float(c.theta))||float(c.theta)<=0||
     !std::isfinite(float(c.epsilon))||float(c.epsilon)<=0)throw std::invalid_argument("invalid attention config");
  // Kernels currently use int indexing; reject every potentially overflowing span.
  uint64_t qw=mul(c.query_heads,c.head_dim),kw=mul(c.kv_heads,c.head_dim);
  for(uint64_t n:{mul(c.max_chunk,mul(2,qw)),mul(c.context,kw),mul(c.hidden,mul(2,qw)),mul(c.hidden,kw),mul(c.max_chunk,c.hidden)})
    if(n>INT_MAX-256)throw std::invalid_argument("attention span exceeds int kernel limit");
  impl_=std::make_unique<Impl>(c,budget,headroom);auto& s=*impl_;
  retain_on_cuda_failure<CudaFailure>(impl_, [&] {
    s.wq=s.weight(w.qg,mul(c.hidden,2*qw));s.wk=s.weight(w.k,mul(c.hidden,kw));s.wv=s.weight(w.v,mul(c.hidden,kw));s.wo=s.weight(w.o,mul(c.hidden,qw));
    s.qn=s.weight(w.qnorm,c.head_dim);s.kn=s.weight(w.knorm,c.head_dim);
    s.keys=s.alloc(mul(c.context,kw));s.values=s.alloc(mul(c.context,kw));
    s.x=s.alloc(mul(c.max_chunk,c.hidden));s.qg=s.alloc(mul(c.max_chunk,2*qw));
    s.q=s.alloc(mul(c.max_chunk,qw));s.gate=s.alloc(mul(c.max_chunk,qw));s.k=s.alloc(mul(c.max_chunk,kw));s.v=s.alloc(mul(c.max_chunk,kw));
    s.att=s.alloc(mul(c.max_chunk,qw));s.out=s.alloc(mul(c.max_chunk,c.hidden));
  });
}
FullAttentionSession::~FullAttentionSession(){
  if (impl_ && impl_->state == Impl::State::QUARANTINED) {
    // Device completion is unknown: keep all session-owned allocations alive
    // rather than running Impl's cudaFree loop during exception unwinding.
    std::fputs("attention_session_retained_for_process_teardown\n", stderr);
    (void)impl_.release();
  }
}
int FullAttentionSession::length()const{std::lock_guard<std::mutex> lock(impl_->mutex);return impl_->past;}
uint64_t FullAttentionSession::allocated_bytes()const{return impl_->used;}
void FullAttentionSession::reset(){auto& s=*impl_;std::lock_guard<std::mutex> lock(s.mutex);s.same_device();if(s.state==Impl::State::QUARANTINED)throw std::runtime_error("quarantined attention session");s.state=Impl::State::QUARANTINED;check(cudaDeviceSynchronize());s.past=0;s.state=Impl::State::READY;}
AttentionTrace FullAttentionSession::forward(const std::vector<float>& input,int position,bool trace,const Qwen35MropePositions* mrope){
  auto& s=*impl_;std::lock_guard<std::mutex> lock(s.mutex);s.same_device();const auto& c=s.c;
  if(s.state!=Impl::State::READY)throw std::runtime_error("invalid session: reset required");
  if(input.empty()||input.size()%c.hidden)throw std::invalid_argument("input shape mismatch");
  uint64_t rows64=input.size()/c.hidden;
  if(position!=s.past||rows64>uint64_t(c.max_chunk)||rows64>uint64_t(c.context-s.past))throw std::invalid_argument("position/chunk/context mismatch");
  finite(input);int rows=int(rows64),qw=c.query_heads*c.head_dim,kw=c.kv_heads*c.head_dim;
  int* positions=nullptr;
  CudaAllocationLedger::Id position_id=0;
  std::unique_ptr<CudaResourceUse> position_use;
  std::unique_ptr<CudaResourceUse> position_key_use;
  const uintptr_t position_owner=reinterpret_cast<uintptr_t>(&s);
  if(mrope) {
    if(mrope->time.size()!=rows64||mrope->height.size()!=rows64||mrope->width.size()!=rows64||
       c.mrope_height_section<0||c.mrope_width_section<0||
       c.mrope_height_section>c.rotary_dim/2||c.mrope_width_section>c.rotary_dim/2)
      throw std::invalid_argument("invalid multimodal positions or sections");
    for(const auto* axis:{&mrope->time,&mrope->height,&mrope->width})
      for(int value:*axis)if(value<0)throw std::invalid_argument("negative multimodal position");
  }
  bool dependencies_complete=false;
  try{
  if(mrope) {
    uint64_t bytes=rows64*3*sizeof(int);size_t free=0,total=0;check(cudaMemGetInfo(&free,&total));
    if(bytes>s.budget-s.used||s.headroom>free||bytes>free-s.headroom)throw std::runtime_error("mrope GPU memory admission rejected");
    static_assert(sizeof(int)==sizeof(float), "position allocation requires 32-bit int");
    check(cudaMalloc(&positions,bytes));
    s.used+=bytes;
    // A failed registration never authorizes cleanup: retain the allocation
    // through process teardown if its ownership cannot be established.
    position_id=cuda_allocation_ledger().register_allocation(
        reinterpret_cast<uintptr_t>(positions),position_owner,s.device,bytes,true);
    if (!position_id) throw CudaFailure("position registration failed");
#ifdef NEURX_TEST_FAILURE_INJECTION
    phase57_last_positions = positions;
#endif
    position_use=std::make_unique<CudaResourceUse>(cuda_allocation_ledger(),position_id,position_owner,positions,s.device,nullptr);
    position_key_use=std::make_unique<CudaResourceUse>(cuda_allocation_ledger(),position_id,position_owner,positions,s.device,nullptr);
    position_use->submit_scoped([&](CudaScopedAccess& access) {
      access.copy_from_host(0,mrope->time.data(),rows64*sizeof(int));
      access.copy_from_host(rows64*sizeof(int),mrope->height.data(),rows64*sizeof(int));
      access.copy_from_host(2*rows64*sizeof(int),mrope->width.data(),rows64*sizeof(int));
    });
  }
    check(cudaMemcpy(s.x,input.data(),input.size()*sizeof(float),cudaMemcpyHostToDevice));
    kernels::linear<<<blocks(rows*2*qw),256>>>(s.x,s.wq,s.qg,rows,c.hidden,2*qw,c.bf16);
    kernels::linear<<<blocks(rows*kw),256>>>(s.x,s.wk,s.k,rows,c.hidden,kw,c.bf16);
    kernels::linear<<<blocks(rows*kw),256>>>(s.x,s.wv,s.v,rows,c.hidden,kw,c.bf16);
    kernels::normalize_qg<<<blocks(rows*c.query_heads),256>>>(s.qg,s.qn,s.q,s.gate,rows,c.query_heads,c.head_dim,float(c.epsilon),c.bf16);
    kernels::normalize_k<<<blocks(rows*c.kv_heads),256>>>(s.k,s.kn,rows*c.kv_heads,c.head_dim,float(c.epsilon),c.bf16);
    if(mrope){
      position_use->submit_scoped([&](CudaScopedAccess& access) {
        access.launch([&](void* resource,cudaStream_t stream){
          auto* p=static_cast<int*>(resource);
          kernels::multimodal_partial_rope<<<blocks(rows*c.query_heads*c.rotary_dim/2),256,0,stream>>>(s.q,rows,c.query_heads,c.head_dim,c.rotary_dim,p,p+rows,p+2*rows,c.mrope_height_section,c.mrope_width_section,float(c.theta),c.bf16);
        });
      });
      position_key_use->submit_scoped([&](CudaScopedAccess& access) {
        access.launch([&](void* resource,cudaStream_t stream){
          auto* p=static_cast<int*>(resource);
          kernels::multimodal_partial_rope<<<blocks(rows*c.kv_heads*c.rotary_dim/2),256,0,stream>>>(s.k,rows,c.kv_heads,c.head_dim,c.rotary_dim,p,p+rows,p+2*rows,c.mrope_height_section,c.mrope_width_section,float(c.theta),c.bf16);
        });
      });
    }else{
      kernels::partial_rope<<<blocks(rows*c.query_heads*c.rotary_dim/2),256>>>(s.q,rows,c.query_heads,c.head_dim,c.rotary_dim,position,float(c.theta),c.bf16);
      kernels::partial_rope<<<blocks(rows*c.kv_heads*c.rotary_dim/2),256>>>(s.k,rows,c.kv_heads,c.head_dim,c.rotary_dim,position,float(c.theta),c.bf16);
    }
    check(cudaGetLastError());check(cudaMemcpy(s.keys+position*kw,s.k,rows*kw*sizeof(float),cudaMemcpyDeviceToDevice));
    check(cudaMemcpy(s.values+position*kw,s.v,rows*kw*sizeof(float),cudaMemcpyDeviceToDevice));
    kernels::gated_gqa<<<blocks(rows*qw),256>>>(s.q,s.gate,s.keys,s.values,s.att,rows,position,c.query_heads,c.kv_heads,c.head_dim,c.bf16);
    kernels::linear<<<blocks(rows*c.hidden),256>>>(s.att,s.wo,s.out,rows,qw,c.hidden,c.bf16);
    check(cudaGetLastError());
    check(cudaDeviceSynchronize());
#ifdef NEURX_TEST_FAILURE_INJECTION
    if (mrope && std::getenv("NEURX_TEST_MROPE_SYNC_FAILURE"))
      throw CudaFailure("injected attention synchronization failure after real sync");
#endif
    if (position_use) position_use->complete();
    if (position_key_use) position_key_use->complete();
    dependencies_complete=true;
    AttentionTrace t;t.output=s.read(s.out,rows*c.hidden);
    if(trace){t.q=s.read(s.q,rows*qw);t.k=s.read(s.k,rows*kw);t.v=s.read(s.v,rows*kw);t.attention=s.read(s.att,rows*qw);}
    if (positions) {
      bool owned = position_id != 0;
#ifdef NEURX_TEST_FAILURE_INJECTION
      if (std::getenv("NEURX_TEST_MROPE_OWNERSHIP_FAILURE")) owned = false;
#endif
      if (!owned) {
        s.state=Impl::State::QUARANTINED;
        throw std::logic_error("missing position allocation");
      }
      if (!cuda_allocation_ledger().release(position_id,position_owner,[&]{return cudaFree(positions)==cudaSuccess;}))
        throw CudaFailure("position release denied or failed");
      s.used-=rows64*3*sizeof(int);
    }
    s.past+=rows;return t;
  } catch(const CudaFailure&) {
      s.state=Impl::State::QUARANTINED;
      if (position_id) cuda_allocation_ledger().quarantine(position_id,position_owner,"attention CUDA failure");
      throw;
    } catch(...) {
      if (s.state!=Impl::State::QUARANTINED) s.state=dependencies_complete ? Impl::State::RESET_REQUIRED : Impl::State::QUARANTINED;
      // An unreleased temporary remains owned on every exceptional path.
      if (position_id) {
        s.state=Impl::State::QUARANTINED;
        cuda_allocation_ledger().quarantine(position_id,position_owner,"attention exceptional cleanup");
      }
      throw;
    }
}
}
