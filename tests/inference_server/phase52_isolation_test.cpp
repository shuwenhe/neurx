#include "../../src/serving/native/request_lifecycle.h"
#include "../../src/serving/native/request_scheduler.h"
#include "../../src/serving/native/resource_ledger.h"
#include <atomic>
#include <cassert>
#include <chrono>
#include <future>
#include <thread>
using namespace std::chrono_literals;
int main() {
  using S = RequestLifecycle::State;
  RequestScheduler scheduler(2);
  RequestLifecycle a("tenant", "A"), b("tenant", "B");
  ResourceLedger ar, br;
  assert(a.transition(S::AUTHENTICATED) && a.transition(S::QUEUED));
  assert(b.transition(S::AUTHENTICATED) && b.transition(S::QUEUED));
  assert(scheduler.acquire(1s) == RequestScheduler::Result::acquired);
  assert(a.transition(S::RUNNING));
  assert(ar.acquire({"A", "tenant", "shared", "A"}, "borrow", "MODEL_SESSION_REFERENCE"));
  auto pending = std::async(std::launch::async, [&] { return scheduler.acquire(3s); });
  while (scheduler.queued() != 1) std::this_thread::yield();
  assert(a.cancel("tenant"));
  assert(!br.release("B", "borrow"));
  assert(ar.release("A", "borrow"));
  assert(a.transition(S::CANCELLED));
  scheduler.release();
  assert(pending.get() == RequestScheduler::Result::acquired);
  assert(b.transition(S::RUNNING));
  assert(br.acquire({"B", "tenant", "shared", "B"}, "borrow", "MODEL_SESSION_REFERENCE"));
  assert(br.release("B", "borrow"));
  assert(b.transition(S::COMPLETED));
  scheduler.release();
  assert(a.state() == S::CANCELLED && b.state() == S::COMPLETED);
  assert(ar.outstanding("A") == 0 && br.outstanding("B") == 0);
}
