#pragma once
#include <functional>
#include <mutex>
#include <utility>

// The single authority for admission to the shared model session.
class SessionHealth {
 public:
  enum class State { INITIALIZING, READY, IN_USE, RESETTING, QUARANTINED,
                     RECOVERING, SHUTTING_DOWN, FAILED };
  using Observer = std::function<void(State)>;
  explicit SessionHealth(Observer observer = {}) : observer_(std::move(observer)) {
    if (observer_) observer_(state_);
  }
  State state() const { std::lock_guard<std::mutex> lock(mutex_); return state_; }
  bool initialized() { return change(State::INITIALIZING, State::READY); }
  bool initialization_failed() { return change(State::INITIALIZING, State::FAILED); }
  bool acquire() { return change(State::READY, State::IN_USE); }
  bool release() { return change(State::IN_USE, State::READY); }
  bool begin_reset() { return change(State::IN_USE, State::RESETTING); }
  bool reset_succeeded() { return change(State::RESETTING, State::IN_USE); }
  bool reset_failed() { return change(State::RESETTING, State::QUARANTINED); }
  bool quarantine() {
    std::lock_guard<std::mutex> lock(mutex_);
    if (state_ == State::QUARANTINED) return true;
    if (state_ == State::FAILED || state_ == State::SHUTTING_DOWN) return false;
    set(State::QUARANTINED); return true;
  }
  bool begin_recovery() { return change(State::QUARANTINED, State::RECOVERING); }
  bool recovery_succeeded() { return change(State::RECOVERING, State::READY); }
  bool recovery_failed() { return change(State::RECOVERING, State::FAILED); }
  bool shutdown() {
    std::lock_guard<std::mutex> lock(mutex_);
    if (state_ == State::IN_USE || state_ == State::RESETTING || state_ == State::RECOVERING || state_ == State::SHUTTING_DOWN) return false;
    set(State::SHUTTING_DOWN); return true;
  }
  static const char* name(State s) {
    switch (s) {
      case State::INITIALIZING: return "INITIALIZING";
      case State::READY: return "READY";
      case State::IN_USE: return "IN_USE";
      case State::RESETTING: return "RESETTING";
      case State::QUARANTINED: return "QUARANTINED";
      case State::RECOVERING: return "RECOVERING";
      case State::SHUTTING_DOWN: return "SHUTTING_DOWN";
      case State::FAILED: return "FAILED";
    }
    return "UNKNOWN";
  }
 private:
  bool change(State from, State to) {
    std::lock_guard<std::mutex> lock(mutex_);
    if (state_ != from) return false;
    set(to); return true;
  }
  void set(State state) { state_ = state; if (observer_) observer_(state); }
  mutable std::mutex mutex_;
  State state_ = State::INITIALIZING;
  Observer observer_;
};
