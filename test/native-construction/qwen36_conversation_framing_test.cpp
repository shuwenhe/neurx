#include "../../backend/platform/cuda/qwen35_conversation.h"
#include <cassert>
#include <optional>
#include <stdexcept>
#include <string>
#include <vector>

int main() {
  using neurx::cuda::hybrid::Qwen35Conversation;
  auto encode = [](const std::string& s, bool special) -> std::vector<int32_t> {
    if (s == "<|im_start|>user\n" && special) return {1};
    if (s == "<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n" && special) return {2};
    if (s == "<|im_end|>\n" && special) return {3};
    if (s == "Alice" && !special) return {4};
    if (s == "name?" && !special) return {5};
    throw std::runtime_error("unexpected framing");
  };
  Qwen35Conversation conversation(encode);
  assert((conversation.begin_turn("Alice") == std::vector<int32_t>{1,4,2}));
  conversation.finish_turn(42);
  assert((conversation.begin_turn("name?") == std::vector<int32_t>{42,3,1,5,2}));
  assert((conversation.begin_turn("name?") == std::vector<int32_t>{42,3,1,5,2}));
  conversation.finish_turn(std::nullopt);
  assert((conversation.begin_turn("name?") == std::vector<int32_t>{3,1,5,2}));
  conversation.reset();
  assert((conversation.begin_turn("Alice") == std::vector<int32_t>{1,4,2}));
}
