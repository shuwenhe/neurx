#include "../../src/serving/native/request_scheduler.h"
#include <cassert>
#include <chrono>
#include <future>
#include <thread>
#include <vector>

using namespace std::chrono_literals;
int main() {
  RequestScheduler scheduler(3);
  auto first = scheduler.acquire(1s);
  assert(first == RequestScheduler::Result::acquired);
  std::vector<int> order;
  std::thread one([&] { assert(scheduler.acquire(3s) == RequestScheduler::Result::acquired); order.push_back(1); scheduler.release(); });
  while (scheduler.queued() != 1) std::this_thread::yield();
  std::thread two([&] { assert(scheduler.acquire(3s) == RequestScheduler::Result::acquired); order.push_back(2); scheduler.release(); });
  while (scheduler.queued() != 2) std::this_thread::yield();
  assert(scheduler.acquire(20ms) == RequestScheduler::Result::timeout);
  scheduler.release(); one.join(); two.join();
  assert((order == std::vector<int>{1, 2}));
  assert(scheduler.acquire(1s) == RequestScheduler::Result::acquired);
  auto pending = std::async(std::launch::async, [&] { return scheduler.acquire(3s); });
  while (scheduler.queued() != 1) std::this_thread::yield();
  scheduler.shutdown();
  assert(pending.get() == RequestScheduler::Result::stopped);
  scheduler.release();
  assert(scheduler.acquire(1s) == RequestScheduler::Result::stopped);
}
