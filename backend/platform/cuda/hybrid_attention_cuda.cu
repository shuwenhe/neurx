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
static uintptr_t phase5141_last_attention_owner = 0;
uintptr_t neurx_test_last_attention_owner() { return phase5141_last_attention_owner; }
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
  struct Allocation { float* pointer; CudaAllocationLedger::Id id; };
  int device=0;std::mutex mutex;std::vector<Allocation> allocations;
  uintptr_t owner() const { return reinterpret_cast<uintptr_t>(this); }
  void quarantine_all() noexcept { for (const auto& a:allocations) try { cuda_allocation_ledger().quarantine(a.id,owner(),"attention session uncertain"); } catch (...) {} }
  float *wq=nullptr,*wk=nullptr,*wv=nullptr,*wo=nullptr,*qn=nullptr,*kn=nullptr;
  float *x=nullptr,*qg=nullptr,*q=nullptr,*gate=nullptr,*k=nullptr,*v=nullptr,*att=nullptr,*out=nullptr,*keys=nullptr,*values=nullptr;
  Impl(AttentionConfig config,uint64_t b,uint64_t h):c(config),budget(b),headroom(h){check(cudaGetDevice(&device));
#ifdef NEURX_TEST_FAILURE_INJECTION
    phase5141_last_attention_owner=owner();
#endif
  }
  ~Impl(){
    int previous=0;
    if(cudaGetDevice(&previous)!=cudaSuccess || cudaSetDevice(device)!=cudaSuccess) {
      quarantine_all(); std::fputs("attention_device_selection_failed; allocations retained\n",stderr); return;
    }
    for(const auto& a:allocations) {
      bool released=false;
      try { released=cuda_allocation_ledger().release(a.id,owner(),[&]{return cudaFree(a.pointer)==cudaSuccess;}); }
      catch (...) { released=false; }
      if(!released) { try { cuda_allocation_ledger().quarantine(a.id,owner(),"attention release denied or failed"); } catch (...) {} std::fputs("attention_allocation_release_failed; retained or uncertain\n",stderr); }
    }
    if(cudaSetDevice(previous)!=cudaSuccess) std::fputs("attention_device_restore_failed\n",stderr);
  }
  float* alloc(uint64_t count){
    uint64_t bytes=mul(count,sizeof(float));size_t free=0,total=0;check(cudaMemGetInfo(&free,&total));
    if(bytes>budget-used||headroom>free||bytes>free-headroom)throw std::runtime_error("GPU memory admission rejected");
    float* p=nullptr;check(cudaMalloc(&p,bytes));
    // Never publish a pointer until the allocation has a ledger generation.
    CudaAllocationLedger::Id id=0;
    try { id=cuda_allocation_ledger().register_allocation(reinterpret_cast<uintptr_t>(p),owner(),device,bytes,true); }
    catch (...) { throw CudaFailure("attention allocation registration failed; allocation retained"); }
    if(!id) throw CudaFailure("attention allocation registration denied; allocation retained");
    try { allocations.push_back({p,id}); }
    catch (...) { try { cuda_allocation_ledger().quarantine(id,owner(),"attention bookkeeping failed"); } catch (...) {} throw; }
    // An event-backed empty use establishes that an otherwise unused allocation
    // can be safely reconciled by the same completion-only release path.
    CudaResourceUse initial(cuda_allocation_ledger(),id,owner(),p,device,nullptr,false);
    initial.submit_scoped([](CudaScopedAccess&){}); initial.complete();
    used+=bytes;return p;
  }
  float* weight(const std::vector<float>& v,uint64_t n){
    if(v.size()!=n)throw std::invalid_argument("weight shape mismatch");finite(v);auto p=alloc(n);
    CudaResourceUse upload(cuda_allocation_ledger(),allocations.back().id,owner(),p,device,nullptr,false);
    upload.submit_scoped([&](CudaScopedAccess& access){ access.launch([&](void* pointer,cudaStream_t){check(cudaMemcpy(pointer,v.data(),n*sizeof(float),cudaMemcpyHostToDevice));}); });
    upload.complete();
#ifdef NEURX_TEST_FAILURE_INJECTION
    phase512_last_constructor_allocation = p;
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
  try {
    s.wq=s.weight(w.qg,mul(c.hidden,2*qw));s.wk=s.weight(w.k,mul(c.hidden,kw));s.wv=s.weight(w.v,mul(c.hidden,kw));s.wo=s.weight(w.o,mul(c.hidden,qw));
    s.qn=s.weight(w.qnorm,c.head_dim);s.kn=s.weight(w.knorm,c.head_dim);
    s.keys=s.alloc(mul(c.context,kw));s.values=s.alloc(mul(c.context,kw));
    s.x=s.alloc(mul(c.max_chunk,c.hidden));s.qg=s.alloc(mul(c.max_chunk,2*qw));
    s.q=s.alloc(mul(c.max_chunk,qw));s.gate=s.alloc(mul(c.max_chunk,qw));s.k=s.alloc(mul(c.max_chunk,kw));s.v=s.alloc(mul(c.max_chunk,kw));
    s.att=s.alloc(mul(c.max_chunk,qw));s.out=s.alloc(mul(c.max_chunk,c.hidden));
  } catch (...) {
    // Even a host exception can unwind after CUDA work has been submitted.
    // Until these allocations have authoritative completion tracking, retain
    // the partial owner instead of freeing potentially active allocations.
    if (impl_ && !impl_->allocations.empty()) { impl_->quarantine_all(); (void)impl_.release(); }
    throw;
  }
}
FullAttentionSession::~FullAttentionSession(){
  if (impl_ && impl_->state == Impl::State::QUARANTINED) {
    // Device completion is unknown: keep all session-owned allocations alive
    // rather than running Impl's cudaFree loop during exception unwinding.
    impl_->quarantine_all();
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
  std::vector<std::unique_ptr<CudaResourceUse>> persistent_uses;
  try{
    // The session mutex serializes this entire default-stream operation and KV
    // reuse. Every persistent operand stays leased until readbacks complete.
    persistent_uses.reserve(s.allocations.size());
    for(const auto& a:s.allocations) {
      auto use=std::make_unique<CudaResourceUse>(cuda_allocation_ledger(),a.id,s.owner(),a.pointer,s.device,nullptr,false);
      use->submit_scoped([](CudaScopedAccess&){});
      persistent_uses.push_back(std::move(use));
    }
    // All production operations in this implementation use stream 0. Record
    // each allocation's boundary immediately after its last actual access;
    // wait for these events only after the whole forward has been submitted.
    const auto use_of=[&](float* pointer) -> CudaResourceUse* {
      for(size_t i=0;i<s.allocations.size();++i) if(s.allocations[i].pointer==pointer) return persistent_uses[i].get();
      throw std::logic_error("attention allocation not enrolled");
    };
    const auto record_last=[&](float* pointer) {
      for(size_t i=0;i<s.allocations.size();++i) if(s.allocations[i].pointer==pointer) {
        persistent_uses[i]->record(); return;
      }
      throw std::logic_error("attention allocation not enrolled");
    };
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
    CudaResourceUse::submit_group({use_of(s.x)},[&](CudaScopedGroupAccess& a){a.launch([&](void* const* p,cudaStream_t){check(cudaMemcpy(p[0],input.data(),input.size()*sizeof(float),cudaMemcpyHostToDevice));});});
    CudaResourceUse::submit_group({use_of(s.x),use_of(s.wq),use_of(s.qg)},[&](CudaScopedGroupAccess& a){a.launch([&](void* const* p,cudaStream_t st){kernels::linear<<<blocks(rows*2*qw),256,0,st>>>(static_cast<float*>(p[0]),static_cast<float*>(p[1]),static_cast<float*>(p[2]),rows,c.hidden,2*qw,c.bf16);});});
    record_last(s.wq);
    CudaResourceUse::submit_group({use_of(s.x),use_of(s.wk),use_of(s.k)},[&](CudaScopedGroupAccess& a){a.launch([&](void* const* p,cudaStream_t st){kernels::linear<<<blocks(rows*kw),256,0,st>>>(static_cast<float*>(p[0]),static_cast<float*>(p[1]),static_cast<float*>(p[2]),rows,c.hidden,kw,c.bf16);});});
    record_last(s.wk);
    CudaResourceUse::submit_group({use_of(s.x),use_of(s.wv),use_of(s.v)},[&](CudaScopedGroupAccess& a){a.launch([&](void* const* p,cudaStream_t st){kernels::linear<<<blocks(rows*kw),256,0,st>>>(static_cast<float*>(p[0]),static_cast<float*>(p[1]),static_cast<float*>(p[2]),rows,c.hidden,kw,c.bf16);});});
    record_last(s.x); record_last(s.wv);
    CudaResourceUse::submit_group({use_of(s.qg),use_of(s.qn),use_of(s.q),use_of(s.gate)},[&](CudaScopedGroupAccess& a){a.launch([&](void* const* p,cudaStream_t st){kernels::normalize_qg<<<blocks(rows*c.query_heads),256,0,st>>>(static_cast<float*>(p[0]),static_cast<float*>(p[1]),static_cast<float*>(p[2]),static_cast<float*>(p[3]),rows,c.query_heads,c.head_dim,float(c.epsilon),c.bf16);});});
    record_last(s.qg); record_last(s.qn);
    CudaResourceUse::submit_group({use_of(s.k),use_of(s.kn)},[&](CudaScopedGroupAccess& a){a.launch([&](void* const* p,cudaStream_t st){kernels::normalize_k<<<blocks(rows*c.kv_heads),256,0,st>>>(static_cast<float*>(p[0]),static_cast<float*>(p[1]),rows*c.kv_heads,c.head_dim,float(c.epsilon),c.bf16);});});
    record_last(s.kn);
    if(mrope){
      CudaResourceUse::submit_group({use_of(s.q),position_use.get()},[&](CudaScopedGroupAccess& a){a.launch([&](void* const* p,cudaStream_t st){
        auto* pos=static_cast<int*>(p[1]); kernels::multimodal_partial_rope<<<blocks(rows*c.query_heads*c.rotary_dim/2),256,0,st>>>(static_cast<float*>(p[0]),rows,c.query_heads,c.head_dim,c.rotary_dim,pos,pos+rows,pos+2*rows,c.mrope_height_section,c.mrope_width_section,float(c.theta),c.bf16);
      });});
      CudaResourceUse::submit_group({use_of(s.k),position_key_use.get()},[&](CudaScopedGroupAccess& a){a.launch([&](void* const* p,cudaStream_t st){
        auto* pos=static_cast<int*>(p[1]); kernels::multimodal_partial_rope<<<blocks(rows*c.kv_heads*c.rotary_dim/2),256,0,st>>>(static_cast<float*>(p[0]),rows,c.kv_heads,c.head_dim,c.rotary_dim,pos,pos+rows,pos+2*rows,c.mrope_height_section,c.mrope_width_section,float(c.theta),c.bf16);
      });});
    }else{
      CudaResourceUse::submit_group({use_of(s.q)},[&](CudaScopedGroupAccess& a){a.launch([&](void* const* p,cudaStream_t st){kernels::partial_rope<<<blocks(rows*c.query_heads*c.rotary_dim/2),256,0,st>>>(static_cast<float*>(p[0]),rows,c.query_heads,c.head_dim,c.rotary_dim,position,float(c.theta),c.bf16);});});
      CudaResourceUse::submit_group({use_of(s.k)},[&](CudaScopedGroupAccess& a){a.launch([&](void* const* p,cudaStream_t st){kernels::partial_rope<<<blocks(rows*c.kv_heads*c.rotary_dim/2),256,0,st>>>(static_cast<float*>(p[0]),rows,c.kv_heads,c.head_dim,c.rotary_dim,position,float(c.theta),c.bf16);});});
    }
    check(cudaGetLastError());
    CudaResourceUse::submit_group({use_of(s.keys),use_of(s.k)},[&](CudaScopedGroupAccess& a){a.launch([&](void* const* p,cudaStream_t){check(cudaMemcpy(static_cast<float*>(p[0])+position*kw,p[1],rows*kw*sizeof(float),cudaMemcpyDeviceToDevice));});});
    CudaResourceUse::submit_group({use_of(s.values),use_of(s.v)},[&](CudaScopedGroupAccess& a){a.launch([&](void* const* p,cudaStream_t){check(cudaMemcpy(static_cast<float*>(p[0])+position*kw,p[1],rows*kw*sizeof(float),cudaMemcpyDeviceToDevice));});});
    if(!trace){ record_last(s.k); record_last(s.v); }
    CudaResourceUse::submit_group({use_of(s.q),use_of(s.gate),use_of(s.keys),use_of(s.values),use_of(s.att)},[&](CudaScopedGroupAccess& a){a.launch([&](void* const* p,cudaStream_t st){kernels::gated_gqa<<<blocks(rows*qw),256,0,st>>>(static_cast<float*>(p[0]),static_cast<float*>(p[1]),static_cast<float*>(p[2]),static_cast<float*>(p[3]),static_cast<float*>(p[4]),rows,position,c.query_heads,c.kv_heads,c.head_dim,c.bf16);});});
    record_last(s.gate); record_last(s.keys); record_last(s.values);
    if(!trace) record_last(s.q);
    CudaResourceUse::submit_group({use_of(s.att),use_of(s.wo),use_of(s.out)},[&](CudaScopedGroupAccess& a){a.launch([&](void* const* p,cudaStream_t st){kernels::linear<<<blocks(rows*c.hidden),256,0,st>>>(static_cast<float*>(p[0]),static_cast<float*>(p[1]),static_cast<float*>(p[2]),rows,qw,c.hidden,c.bf16);});});
    record_last(s.wo); if(!trace) record_last(s.att);
    check(cudaGetLastError());
    check(cudaDeviceSynchronize());
#ifdef NEURX_TEST_FAILURE_INJECTION
    if (mrope && std::getenv("NEURX_TEST_MROPE_SYNC_FAILURE"))
      throw CudaFailure("injected attention synchronization failure after real sync");
#endif
    if (position_use) position_use->complete();
    if (position_key_use) position_key_use->complete();
    const auto scoped_read=[&](float* pointer,int n) {
      std::vector<float> result;
      CudaResourceUse::submit_group({use_of(pointer)},[&](CudaScopedGroupAccess& a){a.launch([&](void* const* p,cudaStream_t){result=s.read(static_cast<float*>(p[0]),n);});});
      return result;
    };
    AttentionTrace t;t.output=scoped_read(s.out,rows*c.hidden);
    if(trace){t.q=scoped_read(s.q,rows*qw);t.k=scoped_read(s.k,rows*kw);t.v=scoped_read(s.v,rows*kw);t.attention=scoped_read(s.att,rows*qw);
      record_last(s.q); record_last(s.k); record_last(s.v); record_last(s.att);}
    record_last(s.out);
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
    for(auto& use:persistent_uses) use->complete();
    dependencies_complete=true;
    s.past+=rows;return t;
  } catch(const CudaFailure&) {
      s.quarantine_all();
      s.state=Impl::State::QUARANTINED;
      if (position_id) cuda_allocation_ledger().quarantine(position_id,position_owner,"attention CUDA failure");
      throw;
    } catch(...) {
      if (!dependencies_complete) s.quarantine_all();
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
