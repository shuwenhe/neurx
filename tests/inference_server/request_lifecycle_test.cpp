#include "../../src/serving/native/request_lifecycle.h"
#include <cassert>
#include <thread>
#include <vector>

int main() {
  using S = RequestLifecycle::State;
  RequestLifecycle r("tenant-a", "req-a");
  assert(!r.transition(S::RUNNING));
  assert(r.transition(S::AUTHENTICATED));
  assert(r.transition(S::QUEUED));
  assert(!r.cancel("tenant-b"));
  std::vector<std::thread> threads;
  for (int i = 0; i < 16; ++i) threads.emplace_back([&] { assert(r.cancel("tenant-a")); });
  for (auto& t : threads) t.join();
  assert(r.state() == S::CANCELLATION_PENDING);
  assert(r.transition(S::CANCELLED));
  assert(!r.transition(S::COMPLETED));
  assert(!r.transition(S::CANCELLED));
  RequestLifecycle cleanup_failure("tenant-a", "cleanup-failure");
  assert(cleanup_failure.cancel("tenant-a"));
  assert(cleanup_failure.transition(S::FAILED));
  assert(!cleanup_failure.transition(S::CANCELLED));
  RequestLifecycle done("tenant-b", "req-b");
  assert(done.transition(S::AUTHENTICATED));
  assert(done.transition(S::QUEUED));
  assert(done.transition(S::RUNNING));
  assert(done.transition(S::COMPLETED));
  assert(!done.cancel("tenant-b"));
}
