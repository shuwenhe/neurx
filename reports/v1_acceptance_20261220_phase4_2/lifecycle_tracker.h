#pragma once

#include <atomic>
#include <map>
#include <memory>
#include <mutex>
#include <set>
#include <string>

// Diagnostic-only per-request lifecycle tracking.
// No production semantics changed; purely observational.

struct RequestLifecycleRecord {
  std::string request_id;
  std::string owner_id;
  
  // Terminal state: exactly 1
  std::atomic<uint64_t> terminal_transition_count{0};
  std::string final_terminal_state;
  
  // Registry: exactly 1 for registered requests
  std::atomic<uint64_t> registry_unregister_count{0};
  
  // Worker: exactly 1 acquire and 1 release (or 0 of each if cancelled before acquire)
  std::atomic<uint64_t> worker_acquire_count{0};
  std::atomic<uint64_t> worker_release_count{0};
  
  // CUDA: exactly 1 allocation and 1 release per owned resource
  std::mutex cuda_mutex;
  std::set<std::string> cuda_allocated;
  std::set<std::string> cuda_released;
  
  // KV-cache: request-owned only (not session-owned)
  std::atomic<uint64_t> kv_allocation_count{0};
  std::atomic<uint64_t> kv_release_count{0};
  
  // Cleanup: exactly 1
  std::atomic<uint64_t> cleanup_completion_count{0};
  
  // Timestamps for diagnostics
  int64_t created_ms = 0;
  int64_t terminal_ms = 0;
  int64_t unregistered_ms = 0;
  int64_t cleanup_ms = 0;
};

class LifecycleTracker {
 public:
  static LifecycleTracker& instance() {
    static LifecycleTracker inst;
    return inst;
  }
  
  std::shared_ptr<RequestLifecycleRecord> get_or_create(
      const std::string& request_id, const std::string& owner_id) {
    std::lock_guard<std::mutex> lock(mutex_);
    auto key = std::make_pair(request_id, owner_id);
    auto it = records_.find(key);
    if (it != records_.end()) return it->second;
    
    auto record = std::make_shared<RequestLifecycleRecord>();
    record->request_id = request_id;
    record->owner_id = owner_id;
    record->created_ms = get_monotonic_ms();
    records_[key] = record;
    return record;
  }
  
  std::shared_ptr<RequestLifecycleRecord> get(
      const std::string& request_id, const std::string& owner_id) {
    std::lock_guard<std::mutex> lock(mutex_);
    auto key = std::make_pair(request_id, owner_id);
    auto it = records_.find(key);
    return (it != records_.end()) ? it->second : nullptr;
  }
  
  // Verify invariants for a record (call after request completes)
  struct InvariantCheckResult {
    bool passed;
    std::string message;
  };
  
  InvariantCheckResult check_invariants(
      const std::shared_ptr<RequestLifecycleRecord>& rec) {
    if (!rec) return {false, "null record"};
    
    // Terminal: exactly 1
    if (rec->terminal_transition_count != 1)
      return {false, "terminal_transition_count=" + std::to_string(rec->terminal_transition_count) + " (expected 1)"};
    
    // Registry: 0 or 1 (1 if registered, 0 if rejected)
    if (rec->registry_unregister_count > 1)
      return {false, "registry_unregister_count=" + std::to_string(rec->registry_unregister_count) + " (expected 0 or 1)"};
    
    // Worker: (0,0) or (1,1)
    if ((rec->worker_acquire_count == 0) != (rec->worker_release_count == 0))
      return {false, "worker mismatch: acquire=" + std::to_string(rec->worker_acquire_count) +
              " release=" + std::to_string(rec->worker_release_count)};
    if (rec->worker_acquire_count > 1 || rec->worker_release_count > 1)
      return {false, "worker double-acquire/release: acquire=" + std::to_string(rec->worker_acquire_count) +
              " release=" + std::to_string(rec->worker_release_count)};
    
    // CUDA: same resources allocated and released
    {
      std::lock_guard<std::mutex> cuda_lock(rec->cuda_mutex);
      for (const auto& res : rec->cuda_allocated)
        if (rec->cuda_released.find(res) == rec->cuda_released.end())
          return {false, "CUDA resource " + res + " allocated but not released"};
      for (const auto& res : rec->cuda_released)
        if (rec->cuda_allocated.find(res) == rec->cuda_allocated.end())
          return {false, "CUDA resource " + res + " released but not allocated"};
    }
    
    // KV: (0,0) or (1,1)
    if ((rec->kv_allocation_count == 0) != (rec->kv_release_count == 0))
      return {false, "KV mismatch: allocations=" + std::to_string(rec->kv_allocation_count) +
              " releases=" + std::to_string(rec->kv_release_count)};
    if (rec->kv_allocation_count > 1 || rec->kv_release_count > 1)
      return {false, "KV double-alloc/release: allocations=" + std::to_string(rec->kv_allocation_count) +
              " releases=" + std::to_string(rec->kv_release_count)};
    
    // Cleanup: exactly 1
    if (rec->cleanup_completion_count != 1)
      return {false, "cleanup_completion_count=" + std::to_string(rec->cleanup_completion_count) + " (expected 1)"};
    
    return {true, "OK"};
  }
  
  // Collect all records (for final reporting)
  std::map<std::pair<std::string, std::string>, std::shared_ptr<RequestLifecycleRecord>>
  get_all_records() {
    std::lock_guard<std::mutex> lock(mutex_);
    return records_;
  }
  
  void clear_all() {
    std::lock_guard<std::mutex> lock(mutex_);
    records_.clear();
  }

 private:
  static int64_t get_monotonic_ms() {
    auto now = std::chrono::steady_clock::now();
    return std::chrono::duration_cast<std::chrono::milliseconds>(
        now.time_since_epoch()).count();
  }
  
  std::mutex mutex_;
  std::map<std::pair<std::string, std::string>, std::shared_ptr<RequestLifecycleRecord>> records_;
};
