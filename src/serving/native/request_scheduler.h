#pragma once

#include <algorithm>
#include <chrono>
#include <condition_variable>
#include <cstdint>
#include <deque>
#include <functional>
#include <mutex>

// Serial admission to a single model. The order is the order of admission,
// not the order in which network packets arrived at the listener.
class RequestScheduler {
 public:
  enum class Result { acquired, timeout, full, stopped, cancelled };
  explicit RequestScheduler(size_t capacity) : capacity_(capacity) {}

  Result acquire(std::chrono::milliseconds timeout,
                 const std::function<bool()>& cancelled = {}) {
    std::unique_lock<std::mutex> lock(mutex_);
    if (stopped_) return Result::stopped;
    if (queue_.size() >= capacity_) return Result::full;
    const auto ticket = next_++;
    queue_.push_back(ticket);
    const auto deadline = std::chrono::steady_clock::now() + timeout;
    while (true) {
      const bool was_cancelled = cancelled && cancelled();
      const auto now = std::chrono::steady_clock::now();
      if (stopped_ || was_cancelled || now >= deadline) {
        auto it = std::find(queue_.begin(), queue_.end(), ticket);
        if (it != queue_.end()) queue_.erase(it);
        cv_.notify_all();
        if (stopped_) return Result::stopped;
        return was_cancelled ? Result::cancelled : Result::timeout;
      }
      if (!active_ && !queue_.empty() && queue_.front() == ticket) break;
      cv_.wait_until(lock, std::min(deadline, now + std::chrono::milliseconds(100)));
    }
    queue_.pop_front();
    active_ = true;
    return Result::acquired;
  }
  void release() {
    std::lock_guard<std::mutex> lock(mutex_);
    active_ = false;
    cv_.notify_all();
  }
  void shutdown() {
    std::lock_guard<std::mutex> lock(mutex_);
    stopped_ = true;
    cv_.notify_all();
  }
  size_t queued() {
    std::lock_guard<std::mutex> lock(mutex_);
    return queue_.size();
  }
 private:
  std::mutex mutex_;
  std::condition_variable cv_;
  std::deque<uint64_t> queue_;
  size_t capacity_;
  uint64_t next_ = 0;
  bool active_ = false;
  bool stopped_ = false;
};
