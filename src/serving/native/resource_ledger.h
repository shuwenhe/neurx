#pragma once
#include <chrono>
#include <cstdint>
#include <map>
#include <mutex>
#include <memory>
#include <limits>
#include <optional>
#include <string>
#include <utility>
#include <vector>

class ResourceLedger {
 public:
  struct Identity { std::string request, tenant, session, lifecycle; };
  struct Resource { Identity identity; std::string id, type; int64_t acquired_ns, released_ns; };
  bool acquire(const Identity& identity, const std::string& id, const std::string& type) {
    std::lock_guard<std::mutex> lock(mutex_);
    if (identity.request.empty() || identity.tenant.empty() || identity.session.empty() ||
        identity.lifecycle.empty() || id.empty() || type.empty()) return false;
    return resources_.emplace(id, Resource{identity, id, type, now(), 0}).second;
  }
  bool acquire(const std::string& owner, const std::string& id, const std::string& type) {
    return acquire(Identity{owner, owner, "unspecified", owner}, id, type);
  }
  bool release(const std::string& owner, const std::string& id) {
    std::lock_guard<std::mutex> lock(mutex_);
    auto it = resources_.find(id);
    if (it == resources_.end() || it->second.identity.request != owner || it->second.released_ns) return false;
    it->second.released_ns = now();
    return true;
  }
  std::optional<Resource> get(const std::string& id) const {
    std::lock_guard<std::mutex> lock(mutex_);
    auto it = resources_.find(id);
    if (it == resources_.end()) return std::nullopt;
    return it->second;
  }
  size_t outstanding(const std::string& owner) const {
    std::lock_guard<std::mutex> lock(mutex_);
    size_t n = 0;
    for (const auto& entry : resources_) if (entry.second.identity.request == owner && !entry.second.released_ns) ++n;
    return n;
  }
 private:
  static int64_t now() { return std::chrono::duration_cast<std::chrono::nanoseconds>(std::chrono::steady_clock::now().time_since_epoch()).count(); }
  mutable std::mutex mutex_;
  std::map<std::string, Resource> resources_;
};

#if defined(NEURX_TEST_LEGACY_LEDGER_APIS) && defined(NEURX_PRODUCTION_LEDGER_ENFORCEMENT)
#error "Legacy ledger APIs cannot be enabled in production mode"
#endif

// GPU allocation authority. Unlike the request-reference ledger above, this
// controls actual release and must outlive every registered CUDA allocation.
class CudaAllocationLedger {
 public:
  enum class State { REGISTERED, IN_USE, COMPLETION_PENDING, COMPLETED, RELEASED, QUARANTINED };
  using Id = uint64_t;
  using LeaseId = uint64_t;
  enum class AccessMode { UNSPECIFIED, READ, WRITE };
  // Event records are shared with dependency registrants; CUDA operations on
  // the handle are serialized by this per-event mutex, never the ledger lock.
  struct OwnedEvent {
    enum class Status { CREATED, PUBLISHED, COMPLETED, FAILED };
    std::mutex mutex;
    Id allocation; LeaseId consumer; int device; uintptr_t handle;
    Status status=Status::CREATED;
    OwnedEvent(Id a,LeaseId c,int d,uintptr_t h):allocation(a),consumer(c),device(d),handle(h){}
  };
  struct Dependency { uintptr_t event = 0; bool completed = false; };
  struct LeaseDependency { uintptr_t stream = 0, event = 0; bool completed = false; AccessMode mode = AccessMode::UNSPECIFIED; std::shared_ptr<OwnedEvent> owned_event; bool transaction_claimed = false; };
  struct Entry {
    uintptr_t address, owner, stream, event;
    int device;
    size_t bytes;
    State state;
    std::string reason;
    std::map<uintptr_t, Dependency> consumers;
    bool enforced = false;
    std::map<LeaseId, LeaseDependency> leases;
  };

  Id register_allocation(uintptr_t address, uintptr_t owner, int device, size_t bytes, bool enforce_leases = false) {
    std::lock_guard<std::mutex> lock(mutex_);
#ifndef NEURX_TEST_LEGACY_LEDGER_APIS
    enforce_leases = true;
#endif
    if (!address || !owner || !bytes || next_ == 0) return 0;
    for (const auto& item : entries_)
      if (item.second.address == address && item.second.state != State::RELEASED) return 0;
    const Id id = next_++;
    entries_.emplace(id, Entry{address, owner, 0, 0, device, bytes, State::REGISTERED, {}, {}, enforce_leases, {}});
    return id;
  }
  bool transfer(Id id, uintptr_t owner, uintptr_t next_owner) {
    std::lock_guard<std::mutex> lock(mutex_);
    auto it = entries_.find(id);
    if (!next_owner || it == entries_.end() || it->second.owner != owner ||
        (it->second.state != State::REGISTERED && it->second.state != State::COMPLETED)) return false;
    it->second.owner = next_owner;
    return true;
  }
#ifdef NEURX_TEST_LEGACY_LEDGER_APIS
  // Historical tests only: these methods trust caller-reported completion.
  bool begin_use(Id id, uintptr_t owner, uintptr_t stream) {
    return begin_use_checked(id, owner, stream, 0, -1);
  }
  bool begin_use_checked(Id id, uintptr_t owner, uintptr_t stream, uintptr_t address, int device) {
    std::lock_guard<std::mutex> lock(mutex_);
    auto it = entries_.find(id);
    if (it == entries_.end() || it->second.enforced || it->second.owner != owner ||
        (it->second.state != State::REGISTERED && it->second.state != State::COMPLETED) ||
        (address && (it->second.address != address || it->second.device != device))) return false;
    it->second.stream = stream;
    it->second.event = 0;
    it->second.consumers.clear();
    it->second.consumers.emplace(stream, Dependency{});
    it->second.state = State::IN_USE;
    return true;
  }
  bool add_consumer(Id id, uintptr_t owner, uintptr_t stream) {
    std::lock_guard<std::mutex> lock(mutex_);
    auto it = entries_.find(id);
    if (it == entries_.end() || it->second.enforced || it->second.owner != owner || it->second.state != State::IN_USE) return false;
    return it->second.consumers.emplace(stream, Dependency{}).second;
  }
  bool record_consumer_event(Id id, uintptr_t owner, uintptr_t stream, uintptr_t event) {
    std::lock_guard<std::mutex> lock(mutex_);
    auto it = entries_.find(id);
    if (!event || it == entries_.end() || it->second.enforced || it->second.owner != owner || it->second.state != State::IN_USE) return false;
    auto dep = it->second.consumers.find(stream);
    if (dep == it->second.consumers.end() || dep->second.event) return false;
    for (const auto& item : it->second.consumers) if (item.second.event == event) return false;
    dep->second.event = event;
    return true;
  }
  bool seal_consumers(Id id, uintptr_t owner) {
    std::lock_guard<std::mutex> lock(mutex_);
    auto it = entries_.find(id);
    if (it == entries_.end() || it->second.enforced || it->second.owner != owner || it->second.state != State::IN_USE || it->second.consumers.empty()) return false;
    for (const auto& dep : it->second.consumers) if (!dep.second.event) return false;
    it->second.state = State::COMPLETION_PENDING;
    return true;
  }
  bool consumer_completed(Id id, uintptr_t owner, uintptr_t stream, uintptr_t event) {
    std::lock_guard<std::mutex> lock(mutex_);
    auto it = entries_.find(id);
    if (it == entries_.end() || it->second.enforced || it->second.owner != owner || it->second.state != State::COMPLETION_PENDING) return false;
    auto dep = it->second.consumers.find(stream);
    if (dep == it->second.consumers.end() || dep->second.event != event || dep->second.completed) return false;
    dep->second.completed = true;
    for (const auto& item : it->second.consumers) if (!item.second.completed) return true;
    it->second.state = State::COMPLETED;
    return true;
  }
  bool completion_pending(Id id, uintptr_t owner, uintptr_t event) {
    std::lock_guard<std::mutex> lock(mutex_);
    auto it = entries_.find(id);
    if (!event || it == entries_.end() || it->second.enforced || it->second.owner != owner || it->second.state != State::IN_USE || it->second.consumers.size()!=1 || it->second.consumers.begin()->second.event) return false;
    it->second.consumers.begin()->second.event = event;
    it->second.event = event;
    it->second.state = State::COMPLETION_PENDING;
    return true;
  }
  bool completed(Id id, uintptr_t owner) {
    std::lock_guard<std::mutex> lock(mutex_);
    auto it = entries_.find(id);
    if (it == entries_.end() || it->second.enforced || it->second.owner != owner || it->second.state != State::COMPLETION_PENDING || it->second.consumers.size()!=1) return false;
    it->second.consumers.begin()->second.completed = true;
    it->second.state = State::COMPLETED;
    return true;
  }
#endif
  bool quarantine(Id id, uintptr_t owner, const std::string& reason) {
    std::lock_guard<std::mutex> lock(mutex_);
    auto it = entries_.find(id);
    if (it == entries_.end() || it->second.owner != owner || it->second.state == State::RELEASED) return false;
    it->second.state = State::QUARANTINED;
    it->second.reason = reason;
    return true;
  }
  template<class Release> bool release(Id id, uintptr_t owner, Release&& release_fn) {
    std::lock_guard<std::mutex> lock(mutex_);
    auto it = entries_.find(id);
    if (it == entries_.end() || it->second.owner != owner || it->second.state != State::COMPLETED) return false;
    try {
      if (std::forward<Release>(release_fn)()) { it->second.state = State::RELEASED; return true; }
    } catch (...) { it->second.state = State::QUARANTINED; throw; }
    it->second.state = State::QUARANTINED;
    return false;
  }
  State state(Id id) const {
    std::lock_guard<std::mutex> lock(mutex_);
    auto it = entries_.find(id);
    return it == entries_.end() ? State::QUARANTINED : it->second.state;
  }
  Id last_for_address(uintptr_t address) const {
    std::lock_guard<std::mutex> lock(mutex_);
    for (auto it = entries_.rbegin(); it != entries_.rend(); ++it)
      if (it->second.address == address) return it->first;
    return 0;
  }
  // Read-only extent check; a subsequent lease/transaction remains required.
  bool allocation_covers(Id id, uintptr_t owner, uintptr_t address, int device, size_t bytes) const {
    std::lock_guard<std::mutex> lock(mutex_);
    auto it = entries_.find(id);
    return bytes && it != entries_.end() && it->second.owner == owner &&
           it->second.address == address && it->second.device == device &&
           it->second.bytes >= bytes && it->second.state != State::RELEASED &&
           it->second.state != State::QUARANTINED;
  }
  size_t outstanding(uintptr_t owner) const {
    std::lock_guard<std::mutex> lock(mutex_);
    size_t n = 0;
    for (const auto& item : entries_)
      if (item.second.owner == owner && item.second.state != State::RELEASED) ++n;
    return n;
  }
  size_t lease_count(Id id) const {
    std::lock_guard<std::mutex> lock(mutex_);
    auto it=entries_.find(id);
    return it==entries_.end() ? 0 : it->second.leases.size();
  }
 private:
  friend class CudaResourceUse;
  friend class CudaResourceTransaction;
  LeaseId acquire_lease(Id id, uintptr_t owner, uintptr_t stream, uintptr_t address, int device, size_t& bytes, AccessMode mode, std::vector<std::shared_ptr<OwnedEvent>>& dependencies) {
    std::lock_guard<std::mutex> lock(mutex_);
    auto it=entries_.find(id);
    if (it==entries_.end() || it->second.owner!=owner || it->second.address!=address || it->second.device!=device || !next_lease_) return 0;
    auto& e=it->second;
    if (!e.enforced) {
      if (e.state!=State::REGISTERED || !e.consumers.empty()) return 0;
      e.enforced=true;
    }
    if (e.state!=State::REGISTERED && e.state!=State::IN_USE && e.state!=State::COMPLETED) return 0;
    // Strict users may share only READ/READ. Legacy unspecified users may
    // coexist with each other, but cannot bypass an active strict lease.
    for (const auto& item:e.leases) {
      const auto& prior=item.second;
      if (prior.completed) continue;
      if (mode==AccessMode::UNSPECIFIED && prior.mode==AccessMode::UNSPECIFIED) continue;
      if (mode==AccessMode::READ && prior.mode==AccessMode::READ) continue;
      if (mode==AccessMode::UNSPECIFIED || prior.mode==AccessMode::UNSPECIFIED || !prior.owned_event) return 0;
      dependencies.push_back(prior.owned_event);
    }
    const LeaseId lease=next_lease_++;
    e.leases.emplace(lease,LeaseDependency{stream,0,false,mode,{}});
    bytes=e.bytes;
    e.state=State::IN_USE;
    return lease;
  }
  struct ReservationRequest { Id id; uintptr_t owner, address; int device; AccessMode mode; };
  struct Reservation { LeaseId lease=0; size_t bytes=0; std::vector<std::shared_ptr<OwnedEvent>> dependencies; };
  bool reserve_group(const std::vector<ReservationRequest>& requests, uintptr_t stream, std::vector<Reservation>& result) {
    if (requests.empty()) return false;
    result.clear(); result.resize(requests.size());
    std::lock_guard<std::mutex> lock(mutex_);
    if (!next_lease_ || requests.size()>std::numeric_limits<LeaseId>::max()-next_lease_) return false;
    for(size_t i=0;i<requests.size();++i) {
      const auto& r=requests[i];
      if(r.mode==AccessMode::UNSPECIFIED) return false;
      for(size_t j=0;j<i;++j) if(requests[j].id==r.id) return false;
      auto it=entries_.find(r.id);
      if(it==entries_.end() || !it->second.enforced || it->second.owner!=r.owner || it->second.address!=r.address || it->second.device!=r.device ||
         (it->second.state!=State::REGISTERED && it->second.state!=State::IN_USE && it->second.state!=State::COMPLETED)) return false;
      for(const auto& item:it->second.leases) {
        const auto& prior=item.second;
        if(prior.completed || (r.mode==AccessMode::UNSPECIFIED && prior.mode==AccessMode::UNSPECIFIED) || (r.mode==AccessMode::READ && prior.mode==AccessMode::READ)) continue;
        if(r.mode==AccessMode::UNSPECIFIED || prior.mode==AccessMode::UNSPECIFIED || !prior.owned_event) return false;
        result[i].dependencies.push_back(prior.owned_event);
      }
      result[i].bytes=it->second.bytes;
    }
    size_t inserted=0;
    try {
      for(size_t i=0;i<requests.size();++i) {
        const auto lease=next_lease_++;
        entries_.find(requests[i].id)->second.leases.emplace(lease,LeaseDependency{stream,0,false,requests[i].mode,{}});
        result[i].lease=lease; ++inserted;
      }
    } catch (...) {
      for(size_t i=0;i<inserted;++i) entries_.find(requests[i].id)->second.leases.erase(result[i].lease);
      throw;
    }
    for(const auto& r:requests) entries_.find(r.id)->second.state=State::IN_USE;
    return true;
  }
  void quarantine_group(const std::vector<ReservationRequest>& requests) noexcept {
    try {
      std::lock_guard<std::mutex> lock(mutex_);
      for(const auto& r:requests) {
        auto it=entries_.find(r.id);
        if(it!=entries_.end() && it->second.owner==r.owner && it->second.state!=State::RELEASED) it->second.state=State::QUARANTINED;
      }
    } catch (...) {}
  }
  struct EventPublication { Id id; uintptr_t owner; LeaseId lease; uintptr_t stream; std::shared_ptr<OwnedEvent> event; };
  bool publish_group(const std::vector<EventPublication>& pubs) {
    std::lock_guard<std::mutex> lock(mutex_);
    for(const auto& p:pubs) {
      auto it=entries_.find(p.id);
      if(it==entries_.end() || it->second.owner!=p.owner || it->second.state!=State::IN_USE || !p.event || !p.event->handle || p.event->allocation!=p.id || p.event->consumer!=p.lease || p.event->device!=it->second.device) return false;
      auto dep=it->second.leases.find(p.lease);
      if(dep==it->second.leases.end() || dep->second.stream!=p.stream || dep->second.event || dep->second.completed || !dep->second.transaction_claimed) return false;
    }
    for(const auto& p:pubs) { auto& dep=entries_.find(p.id)->second.leases.find(p.lease)->second; dep.event=p.event->handle; dep.owned_event=p.event; }
    return true;
  }
  bool finish_group(const std::vector<EventPublication>& pubs) {
    std::lock_guard<std::mutex> lock(mutex_);
    for(const auto& p:pubs) {
      auto it=entries_.find(p.id);
      if(it==entries_.end() || it->second.owner!=p.owner || it->second.state!=State::IN_USE || !p.event) return false;
      auto dep=it->second.leases.find(p.lease);
      if(dep==it->second.leases.end() || dep->second.stream!=p.stream || dep->second.event!=p.event->handle || dep->second.completed) return false;
    }
    for(const auto& p:pubs) {
      auto& e=entries_.find(p.id)->second; e.leases.find(p.lease)->second.completed=true;
      bool all=true; for(const auto& item:e.leases) if(!item.second.completed) { all=false; break; }
      if(all) e.state=State::COMPLETED;
    }
    return true;
  }
  template<class Submit> bool submit_lease(Id id, uintptr_t owner, LeaseId lease, Submit&& submit) {
    std::lock_guard<std::mutex> lock(mutex_);
    auto it=entries_.find(id);
    if (it==entries_.end() || !it->second.enforced || it->second.owner!=owner || it->second.state!=State::IN_USE) return false;
    auto dep=it->second.leases.find(lease);
    if (dep==it->second.leases.end() || dep->second.completed || dep->second.event) return false;
    std::forward<Submit>(submit)();
    return true;
  }
  struct GroupClaim { Id id; uintptr_t owner; LeaseId lease; uintptr_t stream; };
  template<class Submit> bool submit_group(const std::vector<GroupClaim>& claims, Submit&& submit) {
    std::lock_guard<std::mutex> lock(mutex_);
    if (claims.empty()) return false;
    for (const auto& claim:claims) {
      auto it=entries_.find(claim.id);
      if (it==entries_.end() || !it->second.enforced || it->second.owner!=claim.owner || it->second.state!=State::IN_USE) return false;
      auto dep=it->second.leases.find(claim.lease);
      if (dep==it->second.leases.end() || dep->second.stream!=claim.stream || dep->second.completed || dep->second.event) return false;
    }
    try {
      std::forward<Submit>(submit)();
    } catch (...) {
      // Quarantine all operands before releasing the ledger mutex, so a
      // concurrent completion/release cannot race a partial submission.
      for (const auto& claim:claims) {
        auto it=entries_.find(claim.id);
        if (it!=entries_.end() && it->second.owner==claim.owner && it->second.state!=State::RELEASED) {
          it->second.state=State::QUARANTINED;
          try { it->second.reason="CUDA group submission failed"; } catch (...) {}
        }
      }
      throw;
    }
    return true;
  }
  // A reserved transaction holds incomplete leases before this claim. Claim
  // each once under the ledger mutex, then release the mutex before invoking
  // CUDA. Quarantine racing a claimed callback retains all allocations; event
  // publication will fail closed if the allocation is no longer IN_USE.
  template<class Submit> bool submit_transaction_group(const std::vector<GroupClaim>& claims, Submit&& submit) {
    {
      std::lock_guard<std::mutex> lock(mutex_);
      if (claims.empty()) return false;
      for (const auto& claim:claims) {
        auto it=entries_.find(claim.id);
        if (it==entries_.end() || !it->second.enforced || it->second.owner!=claim.owner || it->second.state!=State::IN_USE) return false;
        auto dep=it->second.leases.find(claim.lease);
        if (dep==it->second.leases.end() || dep->second.stream!=claim.stream || dep->second.completed || dep->second.event || dep->second.transaction_claimed) return false;
      }
      for (const auto& claim:claims)
        entries_.find(claim.id)->second.leases.find(claim.lease)->second.transaction_claimed=true;
    }
    try { std::forward<Submit>(submit)(); }
    catch (...) {
      std::lock_guard<std::mutex> lock(mutex_);
      for (const auto& claim:claims) {
        auto it=entries_.find(claim.id);
        if (it!=entries_.end() && it->second.owner==claim.owner && it->second.state!=State::RELEASED) {
          it->second.state=State::QUARANTINED;
          try { it->second.reason="CUDA transaction submission failed"; } catch (...) {}
        }
      }
      throw;
    }
    return true;
  }
  bool attach_lease_event(Id id, uintptr_t owner, LeaseId lease, uintptr_t stream, uintptr_t event, const std::shared_ptr<OwnedEvent>& owned) {
    std::lock_guard<std::mutex> lock(mutex_);
    auto it=entries_.find(id);
    if (!event || !owned || owned->allocation!=id || owned->consumer!=lease || owned->handle!=event || it==entries_.end() || owned->device!=it->second.device || !it->second.enforced || it->second.owner!=owner || it->second.state!=State::IN_USE) return false;
    auto dep=it->second.leases.find(lease);
    if (dep==it->second.leases.end() || dep->second.stream!=stream || dep->second.event || dep->second.completed) return false;
    dep->second.event=event;
    dep->second.owned_event=owned;
    return true;
  }
  bool finish_lease(Id id, uintptr_t owner, LeaseId lease, uintptr_t stream, uintptr_t event) {
    std::lock_guard<std::mutex> lock(mutex_);
    auto it=entries_.find(id);
    if (it==entries_.end() || !it->second.enforced || it->second.owner!=owner || it->second.state!=State::IN_USE) return false;
    auto dep=it->second.leases.find(lease);
    if (dep==it->second.leases.end() || dep->second.stream!=stream || dep->second.event!=event || !event || dep->second.completed) return false;
    dep->second.completed=true;
    for (const auto& item:it->second.leases) if (!item.second.completed) return true;
    it->second.state=State::COMPLETED;
    return true;
  }
  mutable std::mutex mutex_;
  std::map<Id, Entry> entries_;
  Id next_ = 1;
  LeaseId next_lease_ = 1;
};

inline CudaAllocationLedger& cuda_allocation_ledger() {
  // Quarantined device objects remain owned through process teardown.
  static auto* ledger = new CudaAllocationLedger;
  return *ledger;
}
