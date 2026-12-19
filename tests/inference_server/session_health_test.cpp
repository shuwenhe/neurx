#include "../../src/serving/native/session_health.h"
#include <cassert>
#include <thread>
#include <atomic>
int main() {
  using S = SessionHealth::State;
  SessionHealth h;
  assert(h.state() == S::INITIALIZING);
  assert(!h.acquire());
  assert(h.initialized());
  assert(h.acquire());
  assert(!h.acquire());
  assert(h.begin_reset());
  assert(!h.acquire());
  assert(h.reset_failed());
  assert(h.state() == S::QUARANTINED);
  assert(!h.acquire());
  assert(!h.initialized());
  assert(h.shutdown());
  assert(!h.acquire());
  SessionHealth recovery;
  assert(recovery.initialized() && recovery.acquire() && recovery.begin_reset());
  assert(recovery.reset_failed() && recovery.begin_recovery());
  assert(!recovery.acquire() && recovery.recovery_failed());
  assert(recovery.state() == S::FAILED && !recovery.acquire());
  for (int i = 0; i < 1000; ++i) {
    SessionHealth race;
    assert(race.initialized());
    std::atomic<int> acquired{0};
    std::thread a([&] { if (race.acquire()) ++acquired; });
    std::thread b([&] { if (race.acquire()) ++acquired; });
    a.join(); b.join();
    assert(acquired == 1);
  }
}
