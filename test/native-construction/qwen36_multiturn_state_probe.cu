#include "../../backend/platform/cuda/qwen35_conversation.h"
#include "../../backend/platform/cuda/qwen35_model_session.h"
#include "../../src/runtime/model/bpe_tokenizer.h"
#include <algorithm>
#include <cmath>
#include <iostream>
#include <stdexcept>

int main(int argc, char** argv) {
  if (argc != 2) throw std::invalid_argument("expected model directory");
  using namespace neurx::cuda::hybrid;
  const auto tokenizer = neurx::runtime::model::bpe_tokenizer::from_directory(argv[1]);
  Qwen35Conversation conversation([&](const std::string& s, bool special) { return tokenizer.encode(s, special); });
  Qwen35ModelSession model(argv[1], 128, 32, 12ULL << 30, 512ULL << 20);
  auto first = conversation.begin_turn("My name is Alice.");
  auto reply = tokenizer.encode("Hello Alice.", false);
  if (reply.empty()) throw std::runtime_error("empty reply");
  model.prefill(first);
  for (size_t i = 0; i + 1 < reply.size(); ++i) model.decode(reply[i]);
  conversation.finish_turn(reply.back());
  auto next = conversation.begin_turn("What is my name?");
  const auto incremental = model.prefill(next);
  const int incremental_length = model.length();
  first.insert(first.end(), reply.begin(), reply.end() - 1);
  first.insert(first.end(), next.begin(), next.end());
  model.reset();
  const auto single = model.prefill(first);
  if (model.length() != incremental_length || model.length() != int(first.size()))
    throw std::runtime_error("incorrect state length");
  float max_abs = 0;
  for (size_t i=0; i<single.size(); ++i) {
    if (!std::isfinite(single[i]) || !std::isfinite(incremental[i])) throw std::runtime_error("nonfinite logits");
    max_abs = std::max(max_abs, std::abs(single[i] - incremental[i]));
  }
  std::cout << "tokens=" << model.length() << " max_abs=" << max_abs << '\n';
  if (max_abs > 1e-5f) throw std::runtime_error("incremental conversation differs from full prefill");
}
