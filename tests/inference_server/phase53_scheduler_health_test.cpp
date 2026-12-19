#include "../../src/serving/native/request_scheduler.h"
#include "../../src/serving/native/request_lifecycle.h"
#include "../../src/serving/native/resource_ledger.h"
#include "../../src/serving/native/session_health.h"
#include <cassert>
#include <chrono>
#include <future>
#include <thread>
using namespace std::chrono_literals;
int main() {
  using S = RequestLifecycle::State;
  RequestScheduler scheduler(4);
  SessionHealth health;
  ResourceLedger ledger;
  RequestLifecycle a("tenant", "A"), b("tenant", "B");
  assert(health.initialized());
  assert(a.transition(S::AUTHENTICATED) && a.transition(S::QUEUED));
  assert(scheduler.acquire(1s) == RequestScheduler::Result::acquired);
  assert(a.transition(S::RUNNING));
  assert(health.acquire());
  assert(ledger.acquire({"A", "tenant", "session", "A"}, "ref", "MODEL_SESSION_REFERENCE"));
  assert(b.transition(S::AUTHENTICATED) && b.transition(S::QUEUED));
  auto next = std::async(std::launch::async, [&] {
    assert(scheduler.acquire(2s) == RequestScheduler::Result::acquired);
    bool admitted = health.acquire();
    scheduler.release();
    return admitted;
  });
  while (scheduler.queued() != 1) std::this_thread::yield();
  assert(a.cancel("tenant"));
  assert(health.begin_reset());
  assert(!health.acquire());
  assert(health.reset_failed());
  assert(ledger.outstanding("A") == 1);
  assert(ledger.release("A", "ref"));
  assert(!ledger.release("A", "ref"));
  assert(a.transition(S::FAILED));
  assert(!a.transition(S::CANCELLED));
  scheduler.release();
  assert(!next.get());
  assert(!health.acquire());
  assert(health.shutdown());
  assert(!health.acquire());
}
