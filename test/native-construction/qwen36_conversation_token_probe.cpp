#include "../../backend/platform/cuda/qwen35_conversation.h"
#include "../../src/runtime/model/bpe_tokenizer.h"
#include <iostream>
#include <stdexcept>

int main(int argc, char** argv) {
  if (argc != 2) throw std::invalid_argument("expected model directory");
  const auto tokenizer = neurx::runtime::model::bpe_tokenizer::from_directory(argv[1]);
  neurx::cuda::hybrid::Qwen35Conversation conversation(
      [&](const std::string& text, bool special) { return tokenizer.encode(text, special); });
  auto tokens = conversation.begin_turn("My name is Alice.");
  const auto answer = tokenizer.encode("Hello Alice.", false);
  if (answer.empty()) throw std::runtime_error("empty answer");
  tokens.insert(tokens.end(), answer.begin(), answer.end() - 1);
  conversation.finish_turn(answer.back());
  const auto next = conversation.begin_turn("What is my name?");
  tokens.insert(tokens.end(), next.begin(), next.end());
  for (auto id : tokens) std::cout << id << '\n';
}
