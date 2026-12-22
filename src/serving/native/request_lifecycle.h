#pragma once

#include <functional>
#include <mutex>
#include <stdexcept>
#include <string>
#include <utility>

// One instance owns the state of one authenticated inference request.
class RequestLifecycle {
 public:
  enum class State { CREATED, AUTHENTICATED, QUEUED, RUNNING, CANCELLATION_PENDING,
                     COMPLETED, FAILED, CANCELLED };
  using Observer = std::function<void(State)>;
  RequestLifecycle(std::string owner, std::string id, Observer observer = {})
      : owner_(std::move(owner)), id_(std::move(id)), observer_(std::move(observer)) {
    if (owner_.empty() || id_.empty()) throw std::invalid_argument("empty request identity");
    if (observer_) observer_(state_);
  }
  bool transition(State next) {
    std::lock_guard<std::mutex> lock(mutex_);
    if (!valid(state_, next)) return false;
    state_ = next;
    if (observer_) observer_(state_);
    return true;
  }
  bool cancel(const std::string& owner) {
    std::lock_guard<std::mutex> lock(mutex_);
    if (owner != owner_ || terminal(state_)) return false;
    if (state_ == State::CANCELLATION_PENDING) return true;
    state_ = State::CANCELLATION_PENDING;
    if (observer_) observer_(state_);
    return true;
  }
  State state() const { std::lock_guard<std::mutex> lock(mutex_); return state_; }
  bool cancellation_pending() const { return state() == State::CANCELLATION_PENDING; }
  // This decision linearizes against cancel() under the same mutex.
  // A caller must already own its resources and must complete or quarantine
  // its authorized submission even if cancellation wins immediately after.
  bool try_authorize_submission() {
    std::lock_guard<std::mutex> lock(mutex_);
    return state_ == State::RUNNING;
  }
  static bool terminal(State s) { return s == State::COMPLETED || s == State::FAILED || s == State::CANCELLED; }
  static const char* name(State s) {
    switch (s) {
      case State::CREATED: return "CREATED"; case State::AUTHENTICATED: return "AUTHENTICATED";
      case State::QUEUED: return "QUEUED"; case State::RUNNING: return "RUNNING";
      case State::CANCELLATION_PENDING: return "CANCELLATION_PENDING";
      case State::COMPLETED: return "COMPLETED"; case State::FAILED: return "FAILED";
      case State::CANCELLED: return "CANCELLED";
    }
    return "UNKNOWN";
  }
 private:
  static bool valid(State from, State to) {
    if (to == State::FAILED) return !terminal(from);
    if (from == State::CREATED) return to == State::AUTHENTICATED;
    if (from == State::AUTHENTICATED) return to == State::QUEUED;
    if (from == State::QUEUED) return to == State::RUNNING;
    if (from == State::RUNNING) return to == State::COMPLETED;
    if (from == State::CANCELLATION_PENDING) return to == State::CANCELLED;
    return false;
  }
  const std::string owner_, id_;
  Observer observer_;
  mutable std::mutex mutex_;
  State state_ = State::CREATED;
};
