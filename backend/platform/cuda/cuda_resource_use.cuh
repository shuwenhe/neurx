#pragma once
#include "../../../src/serving/native/resource_ledger.h"
#include <cuda_runtime.h>
#include <stdexcept>
#include <utility>
#include <vector>
#include <initializer_list>
#ifdef NEURX_TEST_FAILURE_INJECTION
#include <cstdlib>
#endif

class CudaScopedAccess {
 public:
  CudaScopedAccess(const CudaScopedAccess&)=delete;
  CudaScopedAccess& operator=(const CudaScopedAccess&)=delete;
  CudaScopedAccess(CudaScopedAccess&&)=delete;
  void copy_from_host(size_t offset, const void* source, size_t bytes) {
    if (!source || offset>bytes_ || bytes>bytes_-offset) throw std::out_of_range("CUDA resource copy out of bounds");
    auto status=cudaMemcpyAsync(static_cast<unsigned char*>(pointer_)+offset,source,bytes,cudaMemcpyHostToDevice,stream_);
    if(status!=cudaSuccess) throw std::runtime_error(cudaGetErrorString(status));
  }
  template<class Launch> void launch(Launch&& launch_fn) {
    std::forward<Launch>(launch_fn)(pointer_,stream_);
  }
 private:
  friend class CudaResourceUse;
  CudaScopedAccess(void* pointer,size_t bytes,cudaStream_t stream):pointer_(pointer),bytes_(bytes),stream_(stream){}
  void* pointer_;
  size_t bytes_;
  cudaStream_t stream_;
};

// Host-side submission boundary. CUDA callbacks still must not retain the
// provided pointers or submit work on another stream.
class CudaScopedGroupAccess {
 public:
  CudaScopedGroupAccess(const CudaScopedGroupAccess&)=delete;
  CudaScopedGroupAccess& operator=(const CudaScopedGroupAccess&)=delete;
  CudaScopedGroupAccess(CudaScopedGroupAccess&&)=delete;
  template<class Launch> void launch(Launch&& fn) { std::forward<Launch>(fn)(pointers_.data(),stream_); }
 private:
  friend class CudaResourceUse;
  CudaScopedGroupAccess(const std::vector<void*>& pointers,cudaStream_t stream):pointers_(pointers),stream_(stream) {}
  const std::vector<void*>& pointers_;
  cudaStream_t stream_;
};

// One scope owns one consumer stream. Scope exit without verified completion
// quarantines the allocation.
class CudaResourceUse {
 public:
  CudaResourceUse(CudaAllocationLedger& ledger, CudaAllocationLedger::Id id,
                  uintptr_t owner, void* pointer, int device, cudaStream_t stream, bool inject_test_failure=true)
      : ledger_(ledger), id_(id), owner_(owner), pointer_(pointer), device_(device), stream_(stream), inject_test_failure_(inject_test_failure) {
    int current=-1;
    if (!pointer_ || cudaGetDevice(&current)!=cudaSuccess || current!=device_)
      throw std::runtime_error("CUDA resource lease denied");
    lease_id_=ledger_.acquire_lease(id_,owner_,reinterpret_cast<uintptr_t>(stream_),reinterpret_cast<uintptr_t>(pointer_),device_,bytes_);
    if (!lease_id_) throw std::runtime_error("CUDA resource lease denied");
    try {
#ifdef NEURX_TEST_FAILURE_INJECTION
      if (inject_test_failure_ && std::getenv("NEURX_TEST_MROPE_EVENT_CREATE_FAILURE")) throw std::runtime_error("simulated CUDA event creation failure");
#endif
      check(cudaEventCreateWithFlags(&event_,cudaEventDisableTiming));
    } catch (...) { quarantine(); throw; }
  }
  CudaResourceUse(const CudaResourceUse&)=delete;
  CudaResourceUse& operator=(const CudaResourceUse&)=delete;
  ~CudaResourceUse() { if (!completed_) quarantine(); }

#ifdef NEURX_TEST_LEGACY_LEDGER_APIS
  // Historical tests only; normal builds use noncopyable scoped access.
  template<class Submit> void submit(Submit&& submit_fn) {
    if (completed_ || failed_ || recorded_) throw std::logic_error("inactive CUDA lease");
    try {
      submitted_=true;
      if (!ledger_.submit_lease(id_,owner_,lease_id_,[&]{std::forward<Submit>(submit_fn)(pointer_,stream_);}))
        throw std::runtime_error("CUDA lease submission denied");
    } catch (...) { failed_=true; quarantine(); throw; }
  }
#endif
  template<class Submit> void submit_scoped(Submit&& submit_fn) {
    if (completed_ || failed_ || recorded_) throw std::logic_error("inactive CUDA lease");
    try {
      submitted_=true;
      if (!ledger_.submit_lease(id_,owner_,lease_id_,[&]{
        CudaScopedAccess access(pointer_,bytes_,stream_);
        std::forward<Submit>(submit_fn)(access);
      })) throw std::runtime_error("CUDA lease submission denied");
    } catch (...) { failed_=true; quarantine(); throw; }
  }
  template<class Submit> static void submit_group(std::initializer_list<CudaResourceUse*> uses, Submit&& submit_fn) {
    if (uses.size()==0) throw std::logic_error("empty CUDA lease group");
    CudaResourceUse* first=*uses.begin();
    if (!first) throw std::logic_error("invalid CUDA lease group");
    std::vector<CudaAllocationLedger::GroupClaim> claims;
    std::vector<void*> pointers;
    claims.reserve(uses.size()); pointers.reserve(uses.size());
    for (auto* use:uses) {
      if (!use || &use->ledger_!=&first->ledger_ || use->stream_!=first->stream_ || use->device_!=first->device_ || use->completed_ || use->failed_ || use->recorded_)
        throw std::logic_error("invalid CUDA lease group");
      for (const auto& prior:claims) if (prior.id==use->id_) throw std::logic_error("duplicate CUDA allocation in group");
      claims.push_back({use->id_,use->owner_,use->lease_id_,reinterpret_cast<uintptr_t>(use->stream_)});
      pointers.push_back(use->pointer_);
    }
    try {
      for (auto* use:uses) use->submitted_=true;
      if (!first->ledger_.submit_group(claims,[&]{
        CudaScopedGroupAccess access(pointers,first->stream_);
        std::forward<Submit>(submit_fn)(access);
      })) throw std::runtime_error("CUDA lease group submission denied");
    } catch (...) {
      for (auto* use:uses) { use->failed_=true; use->quarantine(); }
      throw;
    }
  }
  // Seal the stream boundary without waiting. No more work may be submitted
  // through this lease after the event has been recorded.
  void record() {
    if (completed_ || failed_ || recorded_ || !submitted_) throw std::logic_error("invalid CUDA lease record");
    try {
#ifdef NEURX_TEST_FAILURE_INJECTION
      if (inject_test_failure_ && std::getenv("NEURX_TEST_MROPE_EVENT_RECORD_FAILURE")) throw std::runtime_error("simulated CUDA event recording failure");
#endif
      check(cudaEventRecord(event_,stream_));
      if (!ledger_.attach_lease_event(id_,owner_,lease_id_,reinterpret_cast<uintptr_t>(stream_),reinterpret_cast<uintptr_t>(event_)))
        throw std::runtime_error("CUDA lease event registration denied");
      recorded_=true;
    } catch (...) { failed_=true; quarantine(); throw; }
  }
  void complete() {
    if (completed_ || failed_ || !submitted_) throw std::logic_error("invalid CUDA lease completion");
    if (!recorded_) record();
    try {
      const auto stream=reinterpret_cast<uintptr_t>(stream_);
      const auto event=reinterpret_cast<uintptr_t>(event_);
      check(cudaEventSynchronize(event_));
      check(cudaEventDestroy(event_));
      event_=nullptr;
      if (!ledger_.finish_lease(id_,owner_,lease_id_,stream,event))
        throw std::runtime_error("CUDA lease completion denied");
      completed_=true;
    } catch (...) { failed_=true; quarantine(); throw; }
  }

 private:
  static void check(cudaError_t status) {
    if (status!=cudaSuccess) throw std::runtime_error(cudaGetErrorString(status));
  }
  void quarantine() noexcept {
    try { ledger_.quarantine(id_,owner_,"abandoned or failed CUDA resource lease"); } catch (...) {}
  }
  CudaAllocationLedger& ledger_;
  CudaAllocationLedger::Id id_;
  CudaAllocationLedger::LeaseId lease_id_=0;
  uintptr_t owner_;
  void* pointer_;
  size_t bytes_=0;
  int device_;
  cudaStream_t stream_;
  cudaEvent_t event_=nullptr;
  bool inject_test_failure_=true;
  bool submitted_=false, recorded_=false, completed_=false, failed_=false;
};
