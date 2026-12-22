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
  friend class CudaResourceTransaction;
  CudaScopedGroupAccess(const std::vector<void*>& pointers,cudaStream_t stream):pointers_(pointers),stream_(stream) {}
  const std::vector<void*>& pointers_;
  cudaStream_t stream_;
};

// One scope owns one consumer stream. Scope exit without verified completion
// quarantines the allocation.
class CudaResourceUse {
 public:
  CudaResourceUse(CudaAllocationLedger& ledger, CudaAllocationLedger::Id id,
                  uintptr_t owner, void* pointer, int device, cudaStream_t stream, bool inject_test_failure=true,
                  CudaAllocationLedger::AccessMode mode=CudaAllocationLedger::AccessMode::UNSPECIFIED)
      : ledger_(ledger), id_(id), owner_(owner), pointer_(pointer), device_(device), stream_(stream), inject_test_failure_(inject_test_failure) {
    int current=-1;
    if (!pointer_ || cudaGetDevice(&current)!=cudaSuccess || current!=device_)
      throw std::runtime_error("CUDA resource lease denied");
    std::vector<std::shared_ptr<CudaAllocationLedger::OwnedEvent>> dependencies;
    lease_id_=ledger_.acquire_lease(id_,owner_,reinterpret_cast<uintptr_t>(stream_),reinterpret_cast<uintptr_t>(pointer_),device_,bytes_,mode,dependencies);
    if (!lease_id_) throw std::runtime_error("CUDA resource lease denied");
    try {
      for (const auto& dep:dependencies) {
        std::lock_guard<std::mutex> lock(dep->mutex);
        if (dep->device!=device_ || dep->status==CudaAllocationLedger::OwnedEvent::Status::FAILED || dep->status==CudaAllocationLedger::OwnedEvent::Status::CREATED)
          throw std::runtime_error("CUDA dependency event unavailable");
        if (dep->status==CudaAllocationLedger::OwnedEvent::Status::PUBLISHED) {
          check(cudaStreamWaitEvent(stream_,reinterpret_cast<cudaEvent_t>(dep->handle),0));
#ifdef NEURX_TEST_FAILURE_INJECTION
          if (std::getenv("NEURX_TEST_AUTO_WAIT_PARTIAL_FAILURE"))
            throw std::runtime_error("simulated partial dependency insertion failure");
#endif
        }
      }
#ifdef NEURX_TEST_FAILURE_INJECTION
      if (inject_test_failure_ && std::getenv("NEURX_TEST_MROPE_EVENT_CREATE_FAILURE")) throw std::runtime_error("simulated CUDA event creation failure");
#endif
      check(cudaEventCreateWithFlags(&event_,cudaEventDisableTiming));
      event_owner_=std::make_shared<CudaAllocationLedger::OwnedEvent>(id_,lease_id_,device_,reinterpret_cast<uintptr_t>(event_));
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
      event_owner_->status=CudaAllocationLedger::OwnedEvent::Status::PUBLISHED;
      if (!ledger_.attach_lease_event(id_,owner_,lease_id_,reinterpret_cast<uintptr_t>(stream_),reinterpret_cast<uintptr_t>(event_),event_owner_))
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
      const auto sync_status=cudaEventSynchronize(event_);
      {
        std::lock_guard<std::mutex> lock(event_owner_->mutex);
        if (sync_status!=cudaSuccess) {
          event_owner_->status=CudaAllocationLedger::OwnedEvent::Status::FAILED;
          check(sync_status);
        }
        const auto destroy_status=cudaEventDestroy(event_);
        if (destroy_status!=cudaSuccess) {
          event_owner_->status=CudaAllocationLedger::OwnedEvent::Status::FAILED;
          check(destroy_status);
        }
        event_owner_->status=CudaAllocationLedger::OwnedEvent::Status::COMPLETED;
        event_=nullptr;
      }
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
  std::shared_ptr<CudaAllocationLedger::OwnedEvent> event_owner_;
  bool inject_test_failure_=true;
  bool submitted_=false, recorded_=false, completed_=false, failed_=false;
};

// A group transaction reserves all allocations under the ledger lock before
// inserting stream waits. An abandoned or partially failed transaction retains
// and quarantines every reserved allocation.
class CudaResourceTransaction {
 public:
  struct Request { CudaAllocationLedger::Id id; uintptr_t owner; void* pointer; CudaAllocationLedger::AccessMode mode; };
  CudaResourceTransaction(CudaAllocationLedger& ledger,int device,cudaStream_t stream,std::initializer_list<Request> requests)
      : CudaResourceTransaction(ledger,device,stream,std::vector<Request>(requests)) {}
  CudaResourceTransaction(CudaAllocationLedger& ledger,int device,cudaStream_t stream,const std::vector<Request>& requests)
      : ledger_(ledger),device_(device),stream_(stream) {
    int current=-1;
    if(cudaGetDevice(&current)!=cudaSuccess || current!=device || requests.empty()) throw std::runtime_error("CUDA group device denied");
    requests_.reserve(requests.size()); pointers_.reserve(requests.size()); events_.reserve(requests.size()); pubs_.reserve(requests.size()); claims_.reserve(requests.size());
    for(const auto& r:requests) { requests_.push_back({r.id,r.owner,reinterpret_cast<uintptr_t>(r.pointer),device,r.mode}); pointers_.push_back(r.pointer); }
    if(!ledger_.reserve_group(requests_,reinterpret_cast<uintptr_t>(stream_),reservations_)) throw std::runtime_error("CUDA group reservation denied");
    reserved_=true;
    try {
      for(size_t i=0;i<requests_.size();++i) {
        for(const auto& dep:reservations_[i].dependencies) {
          std::lock_guard<std::mutex> lock(dep->mutex);
          if(dep->device!=device_ || dep->status==CudaAllocationLedger::OwnedEvent::Status::FAILED || dep->status==CudaAllocationLedger::OwnedEvent::Status::CREATED) throw std::runtime_error("CUDA group dependency unavailable");
          if(dep->status==CudaAllocationLedger::OwnedEvent::Status::PUBLISHED) {
            check(cudaStreamWaitEvent(stream_,reinterpret_cast<cudaEvent_t>(dep->handle),0));
#ifdef NEURX_TEST_FAILURE_INJECTION
            if(std::getenv("NEURX_TEST_GROUP_WAIT_FAILURE")) throw std::runtime_error("simulated group dependency failure");
#endif
          }
        }
        cudaEvent_t raw=nullptr; check(cudaEventCreateWithFlags(&raw,cudaEventDisableTiming));
        events_.push_back(std::make_shared<CudaAllocationLedger::OwnedEvent>(requests_[i].id,reservations_[i].lease,device_,reinterpret_cast<uintptr_t>(raw)));
        claims_.push_back({requests_[i].id,requests_[i].owner,reservations_[i].lease,reinterpret_cast<uintptr_t>(stream_)});
        pubs_.push_back({requests_[i].id,requests_[i].owner,reservations_[i].lease,reinterpret_cast<uintptr_t>(stream_),events_.back()});
      }
    } catch (...) { ledger_.quarantine_group(requests_); throw; }
  }
  CudaResourceTransaction(const CudaResourceTransaction&)=delete;
  CudaResourceTransaction& operator=(const CudaResourceTransaction&)=delete;
  ~CudaResourceTransaction() { if(reserved_ && !completed_) ledger_.quarantine_group(requests_); }
  template<class Submit> void submit(Submit&& fn) {
    if(submitted_ || completed_) throw std::logic_error("invalid CUDA group submission");
    try {
      if(!ledger_.submit_transaction_group(claims_,[&]{CudaScopedGroupAccess access(pointers_,stream_);std::forward<Submit>(fn)(access);})) throw std::runtime_error("CUDA group submission denied");
      for(const auto& event:events_) {
        check(cudaEventRecord(reinterpret_cast<cudaEvent_t>(event->handle),stream_)); event->status=CudaAllocationLedger::OwnedEvent::Status::PUBLISHED;
#ifdef NEURX_TEST_FAILURE_INJECTION
        if(std::getenv("NEURX_TEST_GROUP_RECORD_FAILURE")) throw std::runtime_error("simulated group event recording failure");
#endif
      }
      if(!ledger_.publish_group(pubs_)) throw std::runtime_error("CUDA group publication denied");
      submitted_=true;
    } catch (...) { ledger_.quarantine_group(requests_); throw; }
  }
  void complete() {
    if(!submitted_ || completed_) throw std::logic_error("invalid CUDA group completion");
    try {
      for(const auto& event:events_) check(cudaEventSynchronize(reinterpret_cast<cudaEvent_t>(event->handle)));
      for(const auto& event:events_) {
        std::lock_guard<std::mutex> lock(event->mutex);
        auto status=cudaEventDestroy(reinterpret_cast<cudaEvent_t>(event->handle));
        if(status!=cudaSuccess) { event->status=CudaAllocationLedger::OwnedEvent::Status::FAILED; check(status); }
        event->status=CudaAllocationLedger::OwnedEvent::Status::COMPLETED;
      }
      if(!ledger_.finish_group(pubs_)) throw std::runtime_error("CUDA group completion denied");
      completed_=true;
    } catch (...) { ledger_.quarantine_group(requests_); throw; }
  }
 private:
  static void check(cudaError_t e) {if(e!=cudaSuccess) throw std::runtime_error(cudaGetErrorString(e));}
  CudaAllocationLedger& ledger_; int device_; cudaStream_t stream_;
  std::vector<CudaAllocationLedger::ReservationRequest> requests_;
  std::vector<CudaAllocationLedger::Reservation> reservations_;
  std::vector<CudaAllocationLedger::GroupClaim> claims_;
  std::vector<CudaAllocationLedger::EventPublication> pubs_;
  std::vector<std::shared_ptr<CudaAllocationLedger::OwnedEvent>> events_;
  std::vector<void*> pointers_;
  bool reserved_=false,submitted_=false,completed_=false;
};
