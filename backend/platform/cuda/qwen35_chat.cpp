#include "qwen35_model_session.h"
#include "qwen35_conversation.h"
#include "qwen35_real_layer.h"
#include "../../../src/runtime/model/bpe_tokenizer.h"

#include <nlohmann/json.hpp>
#include <sys/resource.h>
#include <algorithm>
#include <charconv>
#include <chrono>
#include <cstdlib>
#include <fstream>
#include <iostream>
#include <stdexcept>

namespace {

using neurx::runtime::model::bpe_tokenizer;
using neurx::cuda::hybrid::Qwen35ModelSession;
using Clock = std::chrono::steady_clock;

double elapsed(Clock::time_point start) {
  return std::chrono::duration<double>(Clock::now() - start).count();
}

int positive_int(std::string_view input) {
  int value = 0;
  const auto parsed = std::from_chars(input.data(), input.data() + input.size(), value);
  if (parsed.ec != std::errc{} || parsed.ptr != input.data() + input.size() || value <= 0)
    throw std::invalid_argument("expected positive maximum generation length");
  return value;
}

std::vector<int32_t> eos_tokens(const std::string& directory, const bpe_tokenizer& tokenizer) {
  auto file = std::ifstream(directory + "/generation_config.json");
  if (!file) throw std::runtime_error("missing generation_config.json");
  const auto config = nlohmann::json::parse(file);
  const auto& value = config.at("eos_token_id");
  auto ids = value.is_array() ? value.get<std::vector<int32_t>>() : std::vector<int32_t>{value.get<int32_t>()};
  if (ids.empty() || !std::all_of(ids.begin(), ids.end(),
                                   [&](int32_t id) { return tokenizer.has_token_id(id); }))
    throw std::runtime_error("invalid or unassigned Qwen end-of-sequence ID");
  return ids;
}

std::vector<int32_t> prompt_ids(const bpe_tokenizer& tokenizer, const std::string& prompt) {
  auto ids = tokenizer.encode("<|im_start|>user\n");
  const auto content = tokenizer.encode(prompt, false);
  ids.insert(ids.end(), content.begin(), content.end());
  const auto suffix = tokenizer.encode("<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n");
  ids.insert(ids.end(), suffix.begin(), suffix.end());
  return ids;
}

int32_t greedy(const bpe_tokenizer& tokenizer, const std::vector<float>& logits) {
  int32_t best = -1;
  for (size_t id = 0; id < logits.size(); ++id)
    if (tokenizer.has_token_id(id) && (best < 0 || logits[id] > logits[best])) best = id;
  if (best < 0) throw std::runtime_error("Qwen vocabulary has no assigned token IDs");
  return best;
}

}

int main(int argc, char** argv) {
  try {
    if (argc != 3)
      throw std::invalid_argument("usage: qwen35_chat MODEL_DIRECTORY MAX_NEW_TOKENS|--check");
    const std::string directory = argv[1];
    const bool validate = std::string_view(argv[2]) == "--check";
    const char* chunk_option = std::getenv("NEURX_QWEN_PREFILL_CHUNK");
    const std::string_view chunk_value = chunk_option ? chunk_option : "64";
    if (chunk_value != "32" && chunk_value != "64")
      throw std::invalid_argument("NEURX_QWEN_PREFILL_CHUNK must be 32 or 64");
    const int prefill_chunk = chunk_value == "64" ? 64 : 32;
    const auto tokenizer = bpe_tokenizer::from_directory(directory);
    const auto eos = eos_tokens(directory, tokenizer);
    if (validate) {
      const auto checkpoint = neurx::runtime::model::Qwen35CheckpointBinding::open(directory);
      if (checkpoint.config().weight_dtype != "bfloat16")
        throw std::invalid_argument("Qwen CUDA inference requires a BF16 checkpoint");
      if (tokenizer.vocab_size() > checkpoint.config().vocab_size)
        throw std::runtime_error("Qwen tokenizer vocabulary exceeds checkpoint logits");
      if (tokenizer.token_id("<|im_start|>") < 0 || tokenizer.token_id("<|im_end|>") < 0)
        throw std::runtime_error("Qwen tokenizer is missing chat boundary tokens");
      return 0;
    }
    const int max_tokens = positive_int(argv[2]);
    const char* conversation_option = std::getenv("NEURX_CHAT_MULTITURN");
    const bool multiturn = conversation_option && std::string_view(conversation_option) == "1";
    neurx::cuda::hybrid::Qwen35Conversation conversation(
        [&](const std::string& text, bool special) { return tokenizer.encode(text, special); });
    constexpr int context = 2048;
    uint64_t cache_budget = 0;
    if (const char* requested = std::getenv("NEURX_QWEN_CACHE_BUDGET_BYTES")) {
      const std::string_view value(requested);
      const auto parsed = std::from_chars(value.data(), value.data() + value.size(), cache_budget);
      if (parsed.ec != std::errc{} || parsed.ptr != value.data() + value.size() || !cache_budget)
        throw std::invalid_argument("NEURX_QWEN_CACHE_BUDGET_BYTES must be a positive integer");
    }
    Qwen35ModelSession model(directory, context, prefill_chunk, 12ULL << 30, 512ULL << 20, cache_budget);
    std::cerr << "checkpoint_load_s=" << model.checkpoint_seconds()
              << " weight_binding_s=" << model.binding_seconds()
              << " tracked_device_bytes=" << model.allocated_bytes() << '\n';
    if (std::getenv("NEURX_QWEN_REPORT_CACHE")) {
      std::cerr << "cache_layer_slots=";
      const auto slots = model.cache_layer_slots();
      for (size_t i = 0; i < slots.size(); ++i) std::cerr << (i ? "," : "") << slots[i];
      std::cerr << '\n';
    }

    std::string prompt;
    while (std::getline(std::cin, prompt)) {
      if (prompt.empty()) continue;
      if (multiturn && prompt == "/reset") {
        model.reset();
        conversation.reset();
        std::cerr << "conversation_reset=1\n";
        continue;
      }
      const auto tokens = multiturn ? conversation.begin_turn(prompt) : prompt_ids(tokenizer, prompt);
      const int past = multiturn ? model.length() : 0;
      if (max_tokens > context - past || tokens.size() > size_t(context - past - max_tokens + 1))
        throw std::invalid_argument("prompt plus generation exceeds session context");
      if (!multiturn) model.reset();
      const auto begin = Clock::now();
      auto logits = model.prefill(tokens);
      const double prefill = elapsed(begin);
      int generated = 0;
      int decode_steps = 0;
      auto token = greedy(tokenizer, logits);
      const double ttft = elapsed(begin);
      double decode_seconds = 0;
      std::optional<int32_t> pending;
      for (int step = 0; step < max_tokens; ++step) {
        if (std::find(eos.begin(), eos.end(), token) != eos.end()) break;
        ++generated;
        std::cout << tokenizer.decode({token}, true) << std::flush;
        if (step + 1 < max_tokens) {
          const auto decode_begin = Clock::now();
          logits = model.decode(token);
          token = greedy(tokenizer, logits);
          decode_seconds += elapsed(decode_begin);
          ++decode_steps;
        } else {
          pending = token;
        }
      }
      if (multiturn) conversation.finish_turn(pending);
      std::cout << std::endl;
      rusage usage{};
      getrusage(RUSAGE_SELF, &usage);
      std::cerr << "prompt_tokens=" << tokens.size() << " generated_tokens=" << generated
                << " prefill_s=" << prefill << " ttft_s=" << ttft << " decode_s=" << decode_seconds
                << " tpot_s=" << (decode_steps ? decode_seconds / decode_steps : 0)
                << " decode_tokens_per_s=" << (decode_seconds > 0 ? decode_steps / decode_seconds : 0)
                << " peak_rss_kib=" << usage.ru_maxrss;
      if (multiturn) std::cerr << " session_tokens=" << model.length();
      std::cerr << '\n';
    }
    if (std::cin.bad()) throw std::runtime_error("cannot read Qwen prompt");
  } catch (const std::exception& error) {
    std::cerr << "NeurX Qwen3.5 MoE: " << error.what() << '\n';
    return 1;
  }
}
