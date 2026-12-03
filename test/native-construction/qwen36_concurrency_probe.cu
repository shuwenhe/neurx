#include "../../backend/platform/cuda/qwen35_model_session.h"
#include <cuda_runtime.h>
#include <atomic>
#include <chrono>
#include <cmath>
#include <cstdlib>
#include <iostream>
#include <memory>
#include <stdexcept>
#include <string>
#include <thread>
#include <vector>

int main(int argc, char** argv) {
  if (argc != 3) throw std::invalid_argument("expected model directory and concurrency");
  const int count = std::stoi(argv[2]);
  if (count != 1 && count != 2 && count != 4) throw std::invalid_argument("expected 1, 2 or 4");
  using neurx::cuda::hybrid::Qwen35ModelSession;
  using Clock = std::chrono::steady_clock;
  std::vector<std::unique_ptr<Qwen35ModelSession>> models;
  try {
    for (int i=0; i<count; ++i)
      models.push_back(std::make_unique<Qwen35ModelSession>(argv[1], 64, 2, 6ULL<<30, 512ULL<<20));
  } catch (const std::exception& e) {
    std::cerr << "admission_failed after=" << models.size() << " error=" << e.what() << '\n';
    return 2;
  }
  std::atomic<int> ready{0};
  std::atomic<bool> start{false};
  std::vector<double> latency(count);
  std::vector<std::string> errors(count);
  std::vector<std::thread> threads;
  for (int i=0; i<count; ++i) threads.emplace_back([&,i] {
    if (cudaSetDevice(0) != cudaSuccess) { errors[i]="cudaSetDevice"; ++ready; return; }
    ++ready;
    while (!start.load(std::memory_order_acquire)) std::this_thread::yield();
    const auto begin = Clock::now();
    try {
      auto logits = models[i]->prefill({42,43});
      logits = models[i]->decode(44);
      if (models[i]->length() != 3 || logits.empty() || !std::isfinite(logits[0]))
        throw std::runtime_error("invalid output or length");
    } catch (const std::exception& e) { errors[i] = e.what(); }
    latency[i] = std::chrono::duration<double>(Clock::now()-begin).count();
  });
  while (ready.load() != count) std::this_thread::yield();
  const auto begin=Clock::now();
  start.store(true,std::memory_order_release);
  for (auto& thread:threads) thread.join();
  const double wall=std::chrono::duration<double>(Clock::now()-begin).count();
  int passed=0;
  for (int i=0; i<count; ++i) {
    if (errors[i].empty()) ++passed;
    std::cout << "request=" << i << " latency_s=" << latency[i] << " error=" << errors[i] << '\n';
  }
  std::cout << "concurrency=" << count << " passed=" << passed << " wall_s=" << wall
            << " requests_per_s=" << passed/wall << '\n';
  return passed == count ? 0 : 1;
}
