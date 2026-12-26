#include "../../src/runtime/model/glm47/generation_gpu.h"
#include <openssl/sha.h>
#include <chrono>
#include <iomanip>
#include <numeric>
#include <cstdlib>
#include <cstring>
#include <iostream>
#include <sstream>
#include <string>
#include <vector>

int main(int argc, char** argv) {
  if (argc != 4 && argc != 5) {
    std::cerr << "usage: glm47_gpu MODEL.gguf PROMPT MAX_TOKENS [SYSTEM_PROMPT]\n";
    return 2;
  }
  std::string count(argv[3]);
  if (count.empty() || count.find_first_not_of("0123456789") != std::string::npos || count.size() > 4) {
    std::cerr << "MAX_TOKENS must be an integer from 1 to 2048\n";
    return 2;
  }
  unsigned long max_tokens = std::stoul(count);
  if (max_tokens == 0 || max_tokens > 2048) {
    std::cerr << "MAX_TOKENS must be an integer from 1 to 2048\n";
    return 2;
  }
  try {
    auto start = std::chrono::steady_clock::now();
    neurx::glm47::GgufReader reader(argv[1]);
    std::string templ = reader.string_value("tokenizer.chat_template");
    unsigned char digest[SHA256_DIGEST_LENGTH];
    SHA256(reinterpret_cast<const unsigned char*>(templ.data()), templ.size(), digest);
    std::ostringstream hex;
    for (unsigned char byte : digest) hex << std::hex << std::setw(2) << std::setfill('0') << unsigned(byte);
    if (hex.str() != "d63ad536c3c81880043e22ec7fd08db42b4d8fb7c89c7138bc562bfa25281375")
      throw std::runtime_error("unsupported chat template");
    std::vector<neurx::glm47::ChatMessage> messages;
    if (argc == 5) messages.push_back({"system", argv[4]});
    messages.push_back({"user", argv[2]});
    neurx::glm47::GenerationOptions options;
    options.max_tokens = max_tokens;
    double template_load_ms = std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - start).count();
    double ttft_ms = 0, first_prefill_start_ms = 0;
    const bool trace = std::getenv("NEURX_GPU_TRACE") && std::string(std::getenv("NEURX_GPU_TRACE")) == "1";
    auto progress = [&](const char* phase, size_t index, int32_t id, double ms) {
      double elapsed_ms = std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - start).count();
      if (std::strcmp(phase, "prefill") == 0 && index == 0) first_prefill_start_ms = elapsed_ms - ms;
      if (std::strcmp(phase, "sample") == 0 && index == 0) ttft_ms = elapsed_ms;
      if (trace) std::cerr << "phase=" << phase << " index=" << index << " token=" << id << " ms=" << ms << " elapsed_ms=" << elapsed_ms << '\n';
    };
    auto result = neurx::glm47::generate_gpu(argv[1], messages, options, progress);
    auto total_ms = std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - start).count();
    double prefill_ms = std::accumulate(result.prefill_ms.begin(), result.prefill_ms.end(), 0.0);
    double decode_ms = std::accumulate(result.decode_ms.begin(), result.decode_ms.end(), 0.0);
    std::cout << result.text << '\n';
    std::cerr << "stop=" << result.stop_reason << " prompt_tokens=" << result.prompt_ids.size()
              << " generated_tokens=" << result.generated_ids.size() << " kv_bytes=" << result.kv_bytes
              << " template_load_ms=" << template_load_ms << " setup_before_prefill_ms=" << first_prefill_start_ms
              << " tokenize_ms=" << result.tokenize_ms << " prefill_ms=" << prefill_ms
              << " ttft_ms=" << ttft_ms << " decode_ms=" << decode_ms << " total_ms=" << total_ms << '\n';
    return 0;
  } catch (const std::exception& e) {
    std::cerr << "error: " << e.what() << '\n';
    return 1;
  }
}
