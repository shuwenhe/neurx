#include "qwen35_weight_reader.h"
#include <algorithm>
#include <array>
#include <cstring>
#include <limits>
#include <stdexcept>
namespace neurx::runtime::model {
std::vector<float> read_bf16_f32(const TensorSlice& slice, uint64_t budget) {
  if (slice.dtype() != "BF16" || slice.size() % 2 != 0)
    throw std::invalid_argument("expected an aligned BF16 tensor slice");
  const uint64_t elements = slice.size() / 2;
  if (elements > std::numeric_limits<size_t>::max() / sizeof(float) ||
      elements > budget / sizeof(float))
    throw std::length_error("BF16 conversion exceeds output budget");
  std::vector<float> result(static_cast<size_t>(elements));
  std::array<uint8_t, 8192> buffer{};
  for (uint64_t base = 0; base < elements;) {
    const auto count = std::min<uint64_t>(elements - base, buffer.size() / 2);
    slice.copy(base * 2, buffer.data(), count * 2);
    for (uint64_t i = 0; i < count; ++i) {
      uint32_t bits = (uint32_t(buffer[2*i]) | (uint32_t(buffer[2*i+1]) << 8)) << 16;
      std::memcpy(&result[static_cast<size_t>(base + i)], &bits, sizeof(bits));
    }
    base += count;
  }
  return result;
}
}
