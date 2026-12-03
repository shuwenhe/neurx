#pragma once

#include <algorithm>
#include <cstdint>

namespace neurx::cuda::hybrid {

// Reserve cache only when every layer can hold at least one complete route.
inline uint64_t qwen35_cache_capacity(uint64_t room, uint64_t bytes_per_slot,
                                      uint64_t experts, uint64_t top_k) {
  if (!bytes_per_slot || !top_k) return 0;
  const auto slots = std::min({uint64_t{28}, experts, room / bytes_per_slot});
  return slots >= top_k ? slots : 0;
}

}
