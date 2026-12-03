#include "../../backend/platform/cuda/qwen35_cache_capacity.h"
#include <cassert>

int main() {
  using neurx::cuda::hybrid::qwen35_cache_capacity;
  assert(qwen35_cache_capacity(1000, 10, 256, 8) == 28);
  assert(qwen35_cache_capacity(170, 10, 256, 8) == 17);
  assert(qwen35_cache_capacity(79, 10, 256, 8) == 0);
  assert(qwen35_cache_capacity(1000, 10, 12, 8) == 12);
  assert(qwen35_cache_capacity(1000, 0, 256, 8) == 0);
}
