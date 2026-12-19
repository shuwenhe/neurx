#include "../../src/serving/native/request_scheduler.h"
#include <cassert>
#include <chrono>
#include <thread>
#include <vector>

int main() {
  using namespace std::chrono_literals;
  RequestScheduler scheduler(8);
  assert(scheduler.acquire(1s) == RequestScheduler::Result::acquired);
  std::vector<RequestScheduler::Result> results(4);
  std::vector<std::thread> workers;
  for (size_t i = 0; i < results.size(); ++i)
    workers.emplace_back([&, i] { results[i] = scheduler.acquire(10s); });
  const auto deadline = std::chrono::steady_clock::now() + 5s;
  while (scheduler.queued() != results.size() && std::chrono::steady_clock::now() < deadline)
    std::this_thread::yield();
  assert(scheduler.queued() == results.size());
  std::thread first([&] { scheduler.shutdown(); });
  std::thread second([&] { scheduler.shutdown(); });
  first.join(); second.join();
  for (auto& worker : workers) worker.join();
  for (auto result : results) assert(result == RequestScheduler::Result::stopped);
  scheduler.release();
  assert(scheduler.acquire(1s) == RequestScheduler::Result::stopped);
}
