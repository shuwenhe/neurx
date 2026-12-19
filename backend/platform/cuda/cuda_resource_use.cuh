#pragma once
#include "../../../src/serving/native/resource_ledger.h"
#include <cuda_runtime.h>
#include <stdexcept>
#include <utility>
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

// One scope owns one consumer stream. Scope exit without verified completion
// quarantines the allocation.
class CudaResourceUse {
 public:
  CudaResourceUse(CudaAllocationLedger& ledger, CudaAllocationLedger::Id id,
                  uintptr_t owner, void* pointer, int device, cudaStream_t stream)
      : ledger_(ledger), id_(id), owner_(owner), pointer_(pointer), device_(device), stream_(stream) {
    int current=-1;
    if (!pointer_ || cudaGetDevice(&current)!=cudaSuccess || current!=device_)
      throw std::runtime_error("CUDA resource lease denied");
    lease_id_=ledger_.acquire_lease(id_,owner_,reinterpret_cast<uintptr_t>(stream_),reinterpret_cast<uintptr_t>(pointer_),device_,bytes_);
    if (!lease_id_) throw std::runtime_error("CUDA resource lease denied");
    try {
#ifdef NEURX_TEST_FAILURE_INJECTION
      if (std::getenv("NEURX_TEST_MROPE_EVENT_CREATE_FAILURE")) throw std::runtime_error("simulated CUDA event creation failure");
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
    if (completed_ || failed_) throw std::logic_error("inactive CUDA lease");
    try {
      submitted_=true;
      if (!ledger_.submit_lease(id_,owner_,lease_id_,[&]{std::forward<Submit>(submit_fn)(pointer_,stream_);}))
        throw std::runtime_error("CUDA lease submission denied");
    } catch (...) { failed_=true; quarantine(); throw; }
  }
#endif
  template<class Submit> void submit_scoped(Submit&& submit_fn) {
    if (completed_ || failed_) throw std::logic_error("inactive CUDA lease");
    try {
      submitted_=true;
      if (!ledger_.submit_lease(id_,owner_,lease_id_,[&]{
        CudaScopedAccess access(pointer_,bytes_,stream_);
        std::forward<Submit>(submit_fn)(access);
      })) throw std::runtime_error("CUDA lease submission denied");
    } catch (...) { failed_=true; quarantine(); throw; }
  }
  void complete() {
    if (completed_ || failed_ || !submitted_) throw std::logic_error("invalid CUDA lease completion");
    try {
#ifdef NEURX_TEST_FAILURE_INJECTION
    if (std::getenv("NEURX_TEST_MROPE_EVENT_RECORD_FAILURE")) throw std::runtime_error("simulated CUDA event recording failure");
#endif
    check(cudaEventRecord(event_,stream_));
    const auto stream=reinterpret_cast<uintptr_t>(stream_);
    const auto event=reinterpret_cast<uintptr_t>(event_);
    if (!ledger_.attach_lease_event(id_,owner_,lease_id_,stream,event))
      throw std::runtime_error("CUDA lease event registration denied");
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
  bool submitted_=false, completed_=false, failed_=false;
};
