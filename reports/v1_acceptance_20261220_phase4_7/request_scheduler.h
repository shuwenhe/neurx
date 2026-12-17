#pragma once

#include "unified_events.h"
#include <algorithm>
#include <chrono>
#include <condition_variable>
#include <cstdint>
#include <deque>
#include <functional>
#include <mutex>
#include <string>
#include <vector>

// Serial admission to a single model. The order is the order of admission,
// not the order in which network packets arrived at the listener.
class RequestScheduler {
 public:
  enum class Result { acquired, timeout, full, stopped, cancelled };
  struct Event { uint64_t sequence, request, owner, ticket; int64_t time_ns; std::string kind; };
  std::vector<Event> events() { std::lock_guard<std::mutex> lock(mutex_); return events_; }
  explicit RequestScheduler(size_t capacity) : capacity_(capacity) {}

  Result acquire(std::chrono::milliseconds timeout,
                 const std::function<bool()>& cancelled = {}, uint64_t request = 0, uint64_t owner = 0) {
    std::unique_lock<std::mutex> lock(mutex_);
    if (stopped_) return Result::stopped;
    if (queue_.size() >= capacity_) return Result::full;
    const auto ticket = next_++;
    queue_.push_back(ticket);
    record("admitted",request,owner,ticket);
    const auto deadline = std::chrono::steady_clock::now() + timeout;
    while (true) {
      const bool was_cancelled = cancelled && cancelled();
      const auto now = std::chrono::steady_clock::now();
      if (stopped_ || was_cancelled || now >= deadline) {
        auto it = std::find(queue_.begin(), queue_.end(), ticket);
        if (it != queue_.end()) { queue_.erase(it); record(stopped_ ? "stopped" : (was_cancelled ? "cancelled" : "timeout"),request,owner,ticket); }
        cv_.notify_all();
        if (stopped_) return Result::stopped;
        return was_cancelled ? Result::cancelled : Result::timeout;
      }
      if (!active_ && !queue_.empty() && queue_.front() == ticket) break;
      cv_.wait_until(lock, std::min(deadline, now + std::chrono::milliseconds(100)));
    }
    queue_.pop_front();
    active_ = true;
    active_request_ = request; active_owner_ = owner; active_ticket_ = ticket;
    record("acquired",request,owner,ticket);
    return Result::acquired;
  }
  void release(uint64_t request = 0, uint64_t owner = 0) {
    std::lock_guard<std::mutex> lock(mutex_);
    record(!active_ ? "invalid_release" : ((request!=active_request_ || owner!=active_owner_) ? "wrong_owner_release" : "release"), request,owner,active_ticket_);
    active_ = false;
    cv_.notify_all();
  }
  void shutdown() {
    std::lock_guard<std::mutex> lock(mutex_);
    stopped_ = true;
    record("shutdown",0,0,0);
    cv_.notify_all();
  }
  size_t queued() {
    std::lock_guard<std::mutex> lock(mutex_);
    return queue_.size();
  }
 private:
  void record(const char* kind,uint64_t request,uint64_t owner,uint64_t ticket) { auto ns=std::chrono::duration_cast<std::chrono::nanoseconds>(std::chrono::steady_clock::now().time_since_epoch()).count(); events_.push_back(Event{++sequence_,request,owner,ticket,ns,kind}); phase46_events.emit("scheduler",kind,request,owner,ticket,"observed"); }
  uint64_t sequence_=0,active_request_=0,active_owner_=0,active_ticket_=0;
  std::vector<Event> events_;
  std::mutex mutex_;
  std::condition_variable cv_;
  std::deque<uint64_t> queue_;
  size_t capacity_;
  uint64_t next_ = 0;
  bool active_ = false;
  bool stopped_ = false;
};
