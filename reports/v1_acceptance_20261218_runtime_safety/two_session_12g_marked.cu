#include "../../backend/platform/cuda/qwen35_conversation.h"
#include "../../backend/platform/cuda/qwen35_model_session.h"
#include "../../src/runtime/model/bpe_tokenizer.h"
#include <cuda_runtime.h>
#include <algorithm>
#include <iostream>
#include <optional>
#include <stdexcept>
#include <string>
#include <vector>

using namespace neurx::cuda::hybrid;
using neurx::runtime::model::bpe_tokenizer;

std::string turn(Qwen35ModelSession& model, Qwen35Conversation& session,
                 const bpe_tokenizer& tok, const std::string& prompt) {
  auto logits = model.prefill(session.begin_turn(prompt));
  std::optional<int32_t> pending;
  std::string text;
  const auto im_end = tok.token_id("<|im_end|>");
  const auto endoftext = tok.token_id("<|endoftext|>");
  for (int i=0; i<12; ++i) {
    int32_t best = -1;
    for (size_t k=0; k<logits.size(); ++k)
      if (tok.has_token_id(k) && (best < 0 || logits[k] > logits[best])) best = k;
    if (best < 0) throw std::runtime_error("no valid token");
    if (best == im_end || best == endoftext) break;
    text += tok.decode({best}, true);
    if (i == 11) pending = best;
    else logits = model.decode(best);
  }
  session.finish_turn(pending);
  return text;
}

int main(int argc, char** argv) {
  if (argc != 2) throw std::invalid_argument("expected model directory");
  const auto tok = bpe_tokenizer::from_directory(argv[1]);
  size_t before=0,total=0,after=0;
  if (cudaMemGetInfo(&before,&total) != cudaSuccess) throw std::runtime_error("cudaMemGetInfo");
  {
    std::cerr << "constructing A" << std::endl;
    Qwen35ModelSession a(argv[1], 128, 32, 12ULL<<30, 512ULL<<20);
    std::cerr << "A constructed, bytes=" << a.allocated_bytes() << std::endl;
    Qwen35ModelSession b(argv[1], 128, 32, 12ULL<<30, 512ULL<<20);
    std::cerr << "B constructed, bytes=" << b.allocated_bytes() << std::endl;
    Qwen35Conversation ca([&](const std::string& s, bool special) { return tok.encode(s,special); });
    Qwen35Conversation cb([&](const std::string& s, bool special) { return tok.encode(s,special); });
    std::cout << "allocated_a=" << a.allocated_bytes() << " allocated_b=" << b.allocated_bytes() << std::endl;
    std::cout << "A1=" << turn(a,ca,tok,"My name is Alice.") << " length=" << a.length() << std::endl;
    std::cout << "B1=" << turn(b,cb,tok,"My name is Bob.") << " length=" << b.length() << std::endl;
    const auto answer_a = turn(a,ca,tok,"What is my name?");
    std::cout << "A2=" << answer_a << " length=" << a.length() << std::endl;
    if (answer_a.find("Alice") == std::string::npos || answer_a.find("Bob") != std::string::npos)
      throw std::runtime_error("session A did not retain Alice independently");
    const int b_length = b.length();
    a.reset(); ca.reset();
    if (a.length() != 0 || b.length() != b_length) throw std::runtime_error("A reset changed B length");
    const auto answer_b = turn(b,cb,tok,"What is my name?");
    std::cout << "B2=" << answer_b << " length=" << b.length() << std::endl;
    if (answer_b.find("Bob") == std::string::npos || answer_b.find("Alice") != std::string::npos)
      throw std::runtime_error("session B did not retain Bob independently");
  }
  if (cudaMemGetInfo(&after,&total) != cudaSuccess) throw std::runtime_error("cudaMemGetInfo");
  std::cout << "free_before=" << before << " free_after=" << after << std::endl;
}
