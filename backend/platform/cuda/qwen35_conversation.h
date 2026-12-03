#pragma once

#include <cstdint>
#include <functional>
#include <optional>
#include <string>
#include <utility>
#include <vector>

namespace neurx::cuda::hybrid {

// Tracks the output token selected at the generation limit, which has not yet
// been consumed by the decoder. The model's KV and recurrent state stay owned
// by Qwen35ModelSession; this object only constructs the next token suffix.
class Qwen35Conversation {
 public:
  using Encoder = std::function<std::vector<int32_t>(const std::string&, bool)>;
  explicit Qwen35Conversation(Encoder encode) : encode_(std::move(encode)) {}

  std::vector<int32_t> begin_turn(const std::string& prompt) const {
    std::vector<int32_t> result;
    if (pending_) result.push_back(*pending_);
    const auto append = [&](const std::string& value, bool special) {
      auto tokens = encode_(value, special);
      result.insert(result.end(), tokens.begin(), tokens.end());
    };
    if (started_) append("<|im_end|>\n", true);
    append("<|im_start|>user\n", true);
    append(prompt, false);
    append("<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n", true);
    return result;
  }

  void finish_turn(std::optional<int32_t> pending) { started_ = true; pending_ = pending; }
  void reset() { started_ = false; pending_.reset(); }

 private:
  Encoder encode_;
  bool started_ = false;
  std::optional<int32_t> pending_;
};

}
