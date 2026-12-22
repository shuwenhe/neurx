#include "../../src/serving/native/request_lifecycle.h"

#include <atomic>
#include <condition_variable>
#include <iostream>
#include <mutex>
#include <thread>

// These gates are host-side scheduling controls, not GPU completion evidence.
class Gate {
 public:
  void open() {
    std::lock_guard<std::mutex> lock(mutex_);
    open_ = true;
    condition_.notify_all();
  }
  void wait() {
    std::unique_lock<std::mutex> lock(mutex_);
    condition_.wait(lock, [&] { return open_; });
  }
 private:
  std::mutex mutex_;
  std::condition_variable condition_;
  bool open_ = false;
};

static bool start(RequestLifecycle& request) {
  using S = RequestLifecycle::State;
  return request.transition(S::AUTHENTICATED) && request.transition(S::QUEUED) &&
         request.transition(S::RUNNING);
}

int main() {
  {
    RequestLifecycle request("owner", "cancel-first");
    if (!start(request)) return 1;
    Gate go;
    bool authorized = true;
    std::atomic<int> callbacks{0};
    std::thread submitter([&] {
      go.wait();
      authorized = request.try_authorize_submission();
      if (authorized) ++callbacks;
    });
    const bool cancelled = request.cancel("owner");
    go.open();
    submitter.join();
    if (!cancelled || authorized || callbacks != 0) {
      std::cerr << "FAIL cancellation-first: cancelled=" << cancelled
                << " authorized=" << authorized << " callbacks=" << callbacks << '\n';
      return 2;
    }
  }
  {
    RequestLifecycle request("owner", "commit-first");
    if (!start(request)) return 3;
    Gate authorization_returned, continue_callback;
    bool authorized = false;
    std::atomic<int> callbacks{0};
    std::thread submitter([&] {
      authorized = request.try_authorize_submission();
      authorization_returned.open();
      continue_callback.wait();
      if (authorized) ++callbacks;
    });
    authorization_returned.wait();
    const bool cancelled = request.cancel("owner");
    continue_callback.open();
    submitter.join();
    if (!cancelled || !authorized || callbacks != 1 || request.try_authorize_submission()) {
      std::cerr << "FAIL authorization-first: cancelled=" << cancelled
                << " authorized=" << authorized << " callbacks=" << callbacks << '\n';
      return 4;
    }
  }

  constexpr int iterations = 1200;
  int cancelled_first = 0;
  int authorized_first = 0;
  for (int i = 0; i < iterations; ++i) {
    RequestLifecycle request("owner", "race");
    if (!start(request)) return 5;
    Gate ready_submit, ready_cancel, go, cancellation_returned;
    bool authorized = false;
    bool cancelled = false;
    std::atomic<int> callbacks{0};
    std::thread submitter([&] {
      ready_submit.open();
      go.wait();
      authorized = request.try_authorize_submission();
      cancellation_returned.wait();
      if (authorized) ++callbacks;
    });
    std::thread canceller([&] {
      ready_cancel.open();
      go.wait();
      cancelled = request.cancel("owner");
      cancellation_returned.open();
    });
    ready_submit.wait();
    ready_cancel.wait();
    go.open();
    submitter.join();
    canceller.join();
    if (!cancelled || callbacks != (authorized ? 1 : 0) ||
        !request.cancellation_pending() || request.try_authorize_submission()) {
      std::cerr << "FAIL race iteration=" << i << " cancelled=" << cancelled
                << " authorized=" << authorized << " callbacks=" << callbacks << '\n';
      return 6;
    }
    authorized ? ++authorized_first : ++cancelled_first;
  }
  std::cout << "PASS forced cancellation-first and authorization-first; " << iterations
            << " concurrent races, authorized=" << authorized_first
            << " cancelled-before-authorization=" << cancelled_first << '\n';
}
