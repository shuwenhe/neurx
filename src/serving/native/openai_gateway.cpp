#include "serving_socket.h"
#include "request_scheduler.h"
#include "request_lifecycle.h"
#include "resource_ledger.h"
#include "session_health.h"
#ifdef NEURX_TEST_FAILURE_INJECTION
extern "C" void neurx_test_arm_reset_sync_failure();
#endif
#ifdef NEURX_GLM47_CPU
#include "../../../src/runtime/model/glm47/generation.h"
#include "glm47_stream_utf8.h"
#include <openssl/sha.h>
#include <iomanip>
#else
#include "../../../backend/platform/cuda/qwen35_model_session.h"
#include "../../../backend/platform/cuda/attention_cancellation.h"
#include "../../../backend/platform/cuda/qwen35_vision_encoder.h"
#include "../../../src/runtime/model/bpe_tokenizer.h"
#include "../../../src/runtime/model/qwen35_native_image.h"
#endif
#include <nlohmann/json.hpp>
#include <openssl/crypto.h>

#include <algorithm>
#include <atomic>
#include <cctype>
#include <cerrno>
#include <chrono>
#include <csignal>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <iostream>
#include <map>
#include <memory>
#include <mutex>
#include <optional>
#include <set>
#include <sstream>
#include <string>
#include <thread>
#include <utility>
#include <vector>
#include <cstdio>
#include <unistd.h>

using json = nlohmann::json;
#ifndef NEURX_GLM47_CPU
using neurx::cuda::hybrid::Qwen35ModelSession;
using neurx::runtime::model::bpe_tokenizer;
#endif

namespace {
std::atomic<bool> g_running{true};
std::mutex g_log_mutex;
template <typename... Args> void request_log(Args&&... args) {
  std::ostringstream line;
  (line << ... << std::forward<Args>(args));
  std::lock_guard<std::mutex> lock(g_log_mutex);
  std::cerr << line.str() << '\n';
}

struct Config {
  std::string host = "127.0.0.1";
  int port = 8000;
  std::string model;
  std::string served_model = "Qwen3.6-35B-A3B";
  int max_tokens_limit = 256;
  int max_concurrency = 1;
  int queue_capacity = 32;
  int queue_timeout_ms = 600000;
  std::map<std::string, std::string> api_keys; // server-side identity -> secret
};

struct Metrics {
  std::mutex mutex;
  uint64_t requests_total = 0;
  uint64_t requests_failed = 0;
  uint64_t requests_cancelled = 0;
  uint64_t queue_wait_count = 0;
  uint64_t queue_wait_ns_sum = 0;
  uint64_t queue_wait_ns_max = 0;
  uint64_t active_requests = 0;
  uint64_t queued_requests = 0;
  uint64_t prompt_tokens = 0;
  uint64_t generated_tokens = 0;
  uint64_t model_load_count = 0;
};

void handle_signal(int) { g_running = false; }

std::string lower(std::string value) {
  for (char& c : value) c = static_cast<char>(std::tolower(static_cast<unsigned char>(c)));
  return value;
}

int parse_positive(const std::string& value, const char* name) {
  try {
    int parsed = std::stoi(value);
    if (parsed <= 0) throw std::invalid_argument("non-positive");
    return parsed;
  } catch (...) {
    throw std::invalid_argument(std::string("invalid ") + name);
  }
}

Config parse_args(int argc, char** argv) {
  Config config;
  for (int i = 1; i < argc; ++i) {
    std::string arg = argv[i];
    auto take = [&](const char* name) -> std::string {
      if (i + 1 >= argc) throw std::invalid_argument(std::string("missing ") + name);
      return argv[++i];
    };
    if (arg == "--host") config.host = take("--host");
    else if (arg == "--port") config.port = parse_positive(take("--port"), "port");
    else if (arg == "--model") config.model = take("--model");
    else if (arg == "--served-model-name") config.served_model = take("--served-model-name");
    else if (arg == "--max-concurrency") config.max_concurrency = parse_positive(take("--max-concurrency"), "max-concurrency");
    else if (arg == "--queue-capacity") config.queue_capacity = parse_positive(take("--queue-capacity"), "queue-capacity");
    else if (arg == "--queue-timeout-ms") config.queue_timeout_ms = parse_positive(take("--queue-timeout-ms"), "queue-timeout-ms");
    else if (arg == "--help") {
      std::cout << "usage: neurx_serve --model DIR [--host 127.0.0.1] [--port 8000] "
                   "[--served-model-name NAME] [--max-concurrency 1]\n";
      std::exit(0);
    } else throw std::invalid_argument("unknown argument: " + arg);
  }
  const char* single_key = std::getenv("NEURX_API_KEY");
  const char* keys_json = std::getenv("NEURX_API_KEYS");
  if (single_key && *single_key) config.api_keys.emplace("default", single_key);
  if (keys_json && *keys_json) {
    try {
      auto keys = json::parse(keys_json);
      if (!keys.is_object() || keys.empty()) throw std::invalid_argument("invalid keys");
      for (auto it = keys.begin(); it != keys.end(); ++it) {
        if (it.key().empty() || !it.value().is_string() || it.value().get<std::string>().empty() ||
            !config.api_keys.emplace(it.key(), it.value().get<std::string>()).second)
          throw std::invalid_argument("invalid keys");
      }
    } catch (...) { throw std::invalid_argument("invalid NEURX_API_KEYS configuration"); }
  }
  if (config.api_keys.empty()) throw std::invalid_argument("NEURX_API_KEY or NEURX_API_KEYS must be configured");
  for (auto a = config.api_keys.begin(); a != config.api_keys.end(); ++a)
    for (auto b = std::next(a); b != config.api_keys.end(); ++b)
      if (a->second == b->second) throw std::invalid_argument("duplicate API keys are not permitted");
  if (config.model.empty()) throw std::invalid_argument("missing --model");
  if (config.max_concurrency != 1) throw std::invalid_argument("only --max-concurrency 1 is supported");
  return config;
}

std::string escape_json(const std::string& input) {
  return json(input).dump();
}

void increment(Metrics& metrics, uint64_t& field) {
  std::lock_guard<std::mutex> lock(metrics.mutex);
  ++field;
}

std::string http_response(int status, const std::string& reason,
                          const std::string& content_type,
                          const std::string& body,
                          const std::string& extra = "") {
  std::ostringstream out;
  out << "HTTP/1.1 " << status << " " << reason << "\r\n"
      << "Content-Type: " << content_type << "\r\n"
      << "Content-Length: " << body.size() << "\r\n"
      << "Connection: close\r\n"
      << "Cache-Control: no-store\r\n";
  if (!extra.empty()) out << extra;
  out << "\r\n" << body;
  return out.str();
}

std::string openai_error(const std::string& message, const std::string& code,
                         int status) {
  json error = {
    {"error", {
      {"message", message},
      {"type", code},
      {"param", nullptr},
      {"code", code}
    }}
  };
  return error.dump();
}

bool read_http_request(int fd, std::string& request) {
  request.clear();
  char buffer[4096];
  for (int i = 0; g_running && i < 12000 && request.size() < 1048576; ++i) {
    int ready = neurx_net_poll(fd, NEURX_POLL_READ, 50);
    if (ready == 0) continue;
    if (ready & NEURX_POLL_ERROR) return false;
    long long n = neurx_net_read(fd, buffer, sizeof(buffer));
    if (n < 0) return false;
    if (n == 0) break;
    request.append(buffer, static_cast<size_t>(n));
    size_t header_end = request.find("\r\n\r\n");
    if (header_end == std::string::npos) continue;
    size_t content_length = 0;
    size_t pos = 0;
    while (pos < header_end) {
      size_t line_end = request.find("\r\n", pos);
      if (line_end == std::string::npos) break;
      std::string line = request.substr(pos, line_end - pos);
      pos = line_end + 2;
      auto colon = line.find(':');
      if (colon == std::string::npos) continue;
      std::string name = lower(line.substr(0, colon));
      while (!name.empty() && name.back() == ' ') name.pop_back();
      if (name == "content-length") {
        try { content_length = std::stoul(line.substr(colon + 1)); } catch (...) { content_length = 0; }
      }
    }
    if (request.size() >= header_end + 4 + content_length) return true;
  }
  return !request.empty();
}

bool parse_request(const std::string& request, std::string& method,
                   std::string& target, std::string& body) {
  size_t line_end = request.find("\r\n");
  if (line_end == std::string::npos) return false;
  std::istringstream first(request.substr(0, line_end));
  std::string http;
  first >> method >> target >> http;
  size_t body_start = request.find("\r\n\r\n");
  if (body_start != std::string::npos) body = request.substr(body_start + 4);
  return true;
}

struct RequestContext {
  const std::string id;
  const std::string owner;
  RequestLifecycle lifecycle;
  ResourceLedger resources;
  std::atomic<int64_t> cancel_requested_ms{0};
  RequestContext(std::string owner_value, std::string id_value)
      : id(std::move(id_value)), owner(std::move(owner_value)),
        lifecycle(owner, id, [this](RequestLifecycle::State state) {
          request_log("lifecycle timestamp_ms=", neurx_net_monotonic_ms(),
                      " request_id=", id, " owner=", owner,
                      " state=", RequestLifecycle::name(state));
        }) {}
};

std::optional<std::string> request_header(const std::string& raw, const std::string& wanted) {
  std::optional<std::string> result;
  size_t pos = raw.find("\r\n");
  if (pos == std::string::npos) return result;
  pos += 2;
  while (pos < raw.size()) {
    const auto end = raw.find("\r\n", pos);
    if (end == std::string::npos || end == pos) break;
    auto line = raw.substr(pos, end - pos);
    auto colon = line.find(':');
    if (colon != std::string::npos && lower(line.substr(0, colon)) == wanted) {
      if (result) throw std::invalid_argument("duplicate request id header");
      auto value = line.substr(colon + 1);
      auto first = value.find_first_not_of(" \t");
      auto last = value.find_last_not_of(" \t");
      result = first == std::string::npos ? "" : value.substr(first, last - first + 1);
    }
    pos = end + 2;
  }
  return result;
}

bool valid_request_id(const std::string& id) {
  return !id.empty() && id.size() <= 128 && std::all_of(id.begin(), id.end(), [](unsigned char c) {
    return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') ||
           (c >= '0' && c <= '9') || c == '-' || c == '_';
  });
}

struct Runtime {
  Config config;
  Metrics metrics;
  std::mutex model_mutex;
  std::mutex requests_mutex;
  std::map<std::pair<std::string, std::string>, std::shared_ptr<RequestContext>> requests;
#ifdef NEURX_GLM47_CPU
  std::unique_ptr<neurx::glm47::GgufReader> glm_reader;
  std::unique_ptr<neurx::glm47::GlmTokenizer> glm_tokenizer;
  std::unique_ptr<neurx::glm47::GlmCpuModel> glm_model;
#else
  std::unique_ptr<bpe_tokenizer> tokenizer;
  std::unique_ptr<Qwen35ModelSession> model;
#endif
  std::string model_error;
  RequestScheduler scheduler;
  SessionHealth health{[](SessionHealth::State state) {
    request_log("session timestamp_ms=", neurx_net_monotonic_ms(), " state=", SessionHealth::name(state));
  }};

  explicit Runtime(Config c) : config(std::move(c)), scheduler(config.queue_capacity) {}

  ~Runtime() {
    // A failed or interrupted session has no proof that device work drained.
    // Keep the single serving session alive until process teardown instead of
    // invoking its CUDA-owning destructors on an uncertain device state.
#ifndef NEURX_GLM47_CPU
    const auto state = health.state();
    if (model && state != SessionHealth::State::READY) {
      static Qwen35ModelSession* retained_for_process_lifetime = nullptr;
      retained_for_process_lifetime = model.release();
      (void)retained_for_process_lifetime;
      request_log("quarantined_model_retained_for_process_teardown state=", SessionHealth::name(state));
    }
#endif
    health.shutdown();
  }

  bool register_request(const std::shared_ptr<RequestContext>& request) {
    std::lock_guard<std::mutex> lock(requests_mutex);
    return requests.emplace(std::make_pair(request->owner, request->id), request).second;
  }
  void unregister_request(const std::shared_ptr<RequestContext>& request) {
    std::lock_guard<std::mutex> lock(requests_mutex);
    if (request->resources.outstanding(request->id) != 0)
      request_log("resource invariant violation request_id=", request->id, " outstanding=", request->resources.outstanding(request->id));
    auto state = request->lifecycle.state();
    if (!RequestLifecycle::terminal(state)) {
      // An unexpected exit is not proof that cancellation cleanup succeeded.
      request->lifecycle.transition(RequestLifecycle::State::FAILED);
    }
    auto it = requests.find(std::make_pair(request->owner, request->id));
    if (it != requests.end() && it->second == request) requests.erase(it);
  }
  bool cancel_request(const std::string& owner, const std::string& id) {
    std::lock_guard<std::mutex> lock(requests_mutex);
    auto it = requests.find(std::make_pair(owner, id));
    if (it == requests.end() || !it->second->lifecycle.cancel(owner)) return false;
    int64_t expected = 0;
    it->second->cancel_requested_ms.compare_exchange_strong(expected, neurx_net_monotonic_ms());
    return true;
  }
  bool complete_request(const std::shared_ptr<RequestContext>& request,
                        RequestLifecycle::State terminal = RequestLifecycle::State::COMPLETED) {
    std::lock_guard<std::mutex> lock(requests_mutex);
    return request->lifecycle.transition(terminal);
  }

  bool ensure_model() {
    std::lock_guard<std::mutex> lock(model_mutex);
    if (health.state() == SessionHealth::State::READY) return true;
    if (health.state() != SessionHealth::State::INITIALIZING) return false;
    try {
#ifdef NEURX_GLM47_CPU
      glm_reader = std::make_unique<neurx::glm47::GgufReader>(config.model);
      auto templ = glm_reader->string_value("tokenizer.chat_template");
      unsigned char digest[SHA256_DIGEST_LENGTH];
      SHA256(reinterpret_cast<const unsigned char*>(templ.data()), templ.size(), digest);
      std::ostringstream hex;
      for (auto byte : digest) hex << std::hex << std::setw(2) << std::setfill('0') << unsigned(byte);
      if (hex.str() != "d63ad536c3c81880043e22ec7fd08db42b4d8fb7c89c7138bc562bfa25281375")
        throw std::runtime_error("unsupported GLM chat template");
      glm_tokenizer = std::make_unique<neurx::glm47::GlmTokenizer>(*glm_reader);
      glm_model = std::make_unique<neurx::glm47::GlmCpuModel>(config.model);
#else
      tokenizer = std::make_unique<bpe_tokenizer>(bpe_tokenizer::from_directory(config.model));
      model = std::make_unique<Qwen35ModelSession>(
          config.model, 2048, 64, 12ULL << 30, 512ULL << 20);
#endif
      model_error.clear();
      if (!health.initialized()) throw std::logic_error("invalid session initialization transition");
      {
        std::lock_guard<std::mutex> metric_lock(metrics.mutex);
        ++metrics.model_load_count;
      }
      return true;
    } catch (const std::exception& error) {
#ifdef NEURX_GLM47_CPU
      glm_model.reset(); glm_tokenizer.reset(); glm_reader.reset();
#else
      model.reset();
      tokenizer.reset();
#endif
      model_error = error.what();
      request_log("model_initialization_failed=", model_error);
      health.initialization_failed();
      return false;
    }
  }

#ifndef NEURX_GLM47_CPU
  std::vector<int32_t> eos_tokens() const {
    std::ifstream file(config.model + "/generation_config.json");
    if (!file) return {};
    try {
      json config = json::parse(file);
      if (config.at("eos_token_id").is_array())
        return config.at("eos_token_id").get<std::vector<int32_t>>();
      return {config.at("eos_token_id").get<int32_t>()};
    } catch (...) { return {}; }
  }

  std::vector<int32_t> build_prompt(const json& body) {
    std::vector<int32_t> tokens;
    const json& messages = body.at("messages");
    for (const auto& message : messages) {
      std::string role = message.value("role", "");
      if (role != "system" && role != "user" && role != "assistant")
        throw std::invalid_argument("unsupported message role");
      if (!message.contains("content") || !message["content"].is_string())
        throw std::invalid_argument("messages content must be a string");
      std::string start = "<|im_start|>" + role + "\n";
      std::string content = message["content"].get<std::string>();
      auto start_ids = tokenizer->encode(start, true);
      auto content_ids = tokenizer->encode(content, false);
      tokens.insert(tokens.end(), start_ids.begin(), start_ids.end());
      tokens.insert(tokens.end(), content_ids.begin(), content_ids.end());
      auto end_ids = tokenizer->encode("<|im_end|>\n", true);
      tokens.insert(tokens.end(), end_ids.begin(), end_ids.end());
    }
    auto assistant = tokenizer->encode("<|im_start|>assistant\n<think>\n\n</think>\n\n", true);
    tokens.insert(tokens.end(), assistant.begin(), assistant.end());
    return tokens;
  }

  static std::vector<unsigned char> decode_base64(const std::string& input) {
    static const char* alphabet =
        "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    std::vector<unsigned char> output;
    int value = 0;
    int bits = -8;
    for (unsigned char c : input) {
      if (c == '=') break;
      const char* pos = std::strchr(alphabet, c);
      if (!pos) continue;
      value = (value << 6) + static_cast<int>(pos - alphabet);
      bits += 6;
      if (bits >= 0) {
        output.push_back(static_cast<unsigned char>((value >> bits) & 0xff));
        value &= (1 << bits) - 1;
        bits -= 8;
      }
    }
    if (output.size() > 10 * 1024 * 1024)
      throw std::invalid_argument("decoded image exceeds 10 MiB");
    return output;
  }

  std::vector<int32_t> build_prompt_and_images(
      const json& body,
      std::vector<neurx::cuda::hybrid::Qwen35ImageSpan>& spans) {
    spans.clear();
    std::vector<int32_t> tokens;
    bool saw_image = false;
    for (const auto& message : body.at("messages")) {
      std::string role = message.value("role", "");
      if (role != "system" && role != "user" && role != "assistant")
        throw std::invalid_argument("unsupported message role");
      if (!message.contains("content"))
        throw std::invalid_argument("messages content is required");

      auto start_ids = tokenizer->encode("<|im_start|>" + role + "\n", true);
      tokens.insert(tokens.end(), start_ids.begin(), start_ids.end());

      if (message["content"].is_string()) {
        auto text = tokenizer->encode(message["content"].get<std::string>(), false);
        tokens.insert(tokens.end(), text.begin(), text.end());
      } else if (message["content"].is_array()) {
        if (role != "user")
          throw std::invalid_argument("image content is supported only on user messages");
        std::string text;
        for (const auto& part : message["content"]) {
          if (!part.is_object() || !part.contains("type"))
            throw std::invalid_argument("invalid multimodal content part");
          std::string type = part["type"].get<std::string>();
          if (type == "text") {
            if (!part.contains("text") || !part["text"].is_string())
              throw std::invalid_argument("invalid text content");
            text += part["text"].get<std::string>();
          } else if (type == "image_url") {
            if (saw_image)
              throw std::invalid_argument("multiple images are not supported");
            saw_image = true;
            if (!part.contains("image_url") || !part["image_url"].is_object() ||
                !part["image_url"].contains("url"))
              throw std::invalid_argument("invalid image_url");
            std::string url = part["image_url"]["url"].get<std::string>();
            if (url.rfind("data:image/png;base64,", 0) != 0 &&
                url.rfind("data:image/jpeg;base64,", 0) != 0)
              throw std::invalid_argument("only base64 PNG/JPEG data URLs are supported");
            size_t comma = url.find(',');
            if (comma == std::string::npos)
              throw std::invalid_argument("invalid base64 image URL");
            auto bytes = decode_base64(url.substr(comma + 1));
            char path_template[] = "/tmp/neurx_openai_imageXXXXXX";
            int fd = mkstemp(path_template);
            if (fd < 0) throw std::runtime_error("cannot allocate temporary image path");
            for (size_t pos = 0; pos < bytes.size();) {
              ssize_t n = write(fd, bytes.data() + pos, bytes.size() - pos);
              if (n <= 0) { close(fd); std::remove(path_template); throw std::runtime_error("cannot write temporary image"); }
              pos += static_cast<size_t>(n);
            }
            close(fd);
            try {
              neurx::runtime::model::NativeImageConfig native_config =
                  neurx::runtime::model::read_image_config(config.model);
              native_config.max_pixels = 65536;
              neurx::runtime::model::NativeImagePatches image =
                  neurx::runtime::model::preprocess_image_file(path_template, native_config);
              if (image.patch_width != 1536)
                throw std::runtime_error("unsupported checkpoint patch dimensions");
              neurx::cuda::hybrid::Qwen35VisionEncoder encoder(config.model);
              auto visual = encoder.encode(image.pixels, image.grid_h, image.grid_w);
              int32_t image_id = tokenizer->token_id("<|image_pad|>");
              if (image_id < 0) throw std::runtime_error("checkpoint is missing image_pad token");
              auto marker = tokenizer->encode("<|vision_start|>", true);
              tokens.insert(tokens.end(), marker.begin(), marker.end());
              size_t offset = tokens.size();
              tokens.insert(tokens.end(), visual.size() / 2048, image_id);
              spans.push_back({offset, std::move(visual), image.grid_h, image.grid_w});
              marker = tokenizer->encode("<|vision_end|>", true);
              tokens.insert(tokens.end(), marker.begin(), marker.end());
              std::remove(path_template);
            } catch (...) {
              std::remove(path_template);
              throw;
            }
          } else {
            throw std::invalid_argument("unsupported content part: " + type);
          }
        }
        auto text_ids = tokenizer->encode(text, false);
        tokens.insert(tokens.end(), text_ids.begin(), text_ids.end());
      } else {
        throw std::invalid_argument("messages content must be a string or array");
      }
      auto end_ids = tokenizer->encode("<|im_end|>\n", true);
      tokens.insert(tokens.end(), end_ids.begin(), end_ids.end());
    }
    auto assistant = tokenizer->encode("<|im_start|>assistant\n<think>\n\n</think>\n\n", true);
    tokens.insert(tokens.end(), assistant.begin(), assistant.end());
    return tokens;
  }

  int32_t greedy(const std::vector<float>& logits) const {
    int32_t best = -1;
    for (size_t i = 0; i < logits.size(); ++i)
      if (tokenizer->has_token_id(i) && (best < 0 || logits[i] > logits[best])) best = static_cast<int32_t>(i);
    if (best < 0) throw std::runtime_error("Qwen vocabulary has no assigned token IDs");
    return best;
  }

  std::string decode_one(int32_t token) const {
    return tokenizer->decode({token}, true);
  }
#endif
};

struct RequestCancelled : std::exception {
  const char* what() const noexcept override { return "request cancelled or client disconnected"; }
};

void send_all(int fd, const std::string& data) {
  size_t offset = 0;
  while (offset < data.size()) {
    long long sent = neurx_net_write(fd, data.data() + offset, data.size() - offset);
    if (sent == -EPIPE || sent == -ECONNRESET || sent == -ECONNABORTED) throw RequestCancelled();
    if (sent <= 0) throw std::runtime_error("socket write failed");
    offset += static_cast<size_t>(sent);
  }
}

void handle_client(int fd, Runtime& runtime) {
  std::string raw;
  if (!read_http_request(fd, raw)) { neurx_net_close(fd); return; }
  std::string method, target, body;
  if (!parse_request(raw, method, target, body)) {
    std::string response = http_response(400, "Bad Request", "application/json",
                                         openai_error("Malformed HTTP request", "invalid_request_error", 400));
    try { send_all(fd, response); } catch (...) {}
    neurx_net_close(fd);
    return;
  }
  std::optional<std::string> owner;
  try {
    const auto auth = request_header(raw, "authorization");
    if (auth && auth->compare(0, 7, "Bearer ") == 0) {
      const auto token = auth->substr(7);
      for (const auto& entry : runtime.config.api_keys) {
        if (token.size() == entry.second.size() &&
            CRYPTO_memcmp(token.data(), entry.second.data(), token.size()) == 0)
          owner = entry.first;
      }
    }
  } catch (const std::invalid_argument&) { /* duplicate authorization */ }
  if (!owner) {
    try { send_all(fd, http_response(401, "Unauthorized", "application/json",
                                    openai_error("Invalid or missing API key", "authentication_error", 401),
                                    "WWW-Authenticate: Bearer\r\n")); } catch (...) {}
    neurx_net_close(fd);
    return;
  }
  if (method == "GET" && target == "/health") {
    json health{{"status","healthy"},{"service","neurx-inference"},{"ready",(runtime.health.state() == SessionHealth::State::READY)}};
    send_all(fd, http_response(200, "OK", "application/json", health.dump()));
  } else if (method == "GET" && target == "/ready") {
    if ((runtime.health.state() == SessionHealth::State::READY)) {
      send_all(fd, http_response(200, "OK", "application/json", R"({"ready":true})"));
    } else {
      std::string detail = std::string("session state: ") + SessionHealth::name(runtime.health.state());
      send_all(fd, http_response(503, "Service Unavailable", "application/json",
                                  openai_error(detail, "model_not_ready", 503)));
    }
  } else if (method == "GET" && (target == "/v1/models" || target == "/models")) {
    json models{{"object","list"},{"data", json::array({{
      {"id",runtime.config.served_model},{"object","model"},{"created",0},{"owned_by","neurx"}
    }})}};
    send_all(fd, http_response(200, "OK", "application/json", models.dump()));
  } else if (method == "GET" && target == "/metrics") {
    std::lock_guard<std::mutex> lock(runtime.metrics.mutex);
    std::ostringstream metrics;
    metrics << "neurx_requests_total " << runtime.metrics.requests_total << "\n"
            << "neurx_requests_failed_total " << runtime.metrics.requests_failed << "\n"
            << "neurx_cancelled_requests_total " << runtime.metrics.requests_cancelled << "\n"
            << "neurx_queue_wait_seconds_count " << runtime.metrics.queue_wait_count << "\n"
            << "neurx_queue_wait_seconds_sum " << runtime.metrics.queue_wait_ns_sum / 1e9 << "\n"
            << "neurx_queue_wait_seconds_max " << runtime.metrics.queue_wait_ns_max / 1e9 << "\n"
            << "neurx_queue_wait_seconds_average " << (runtime.metrics.queue_wait_count ? runtime.metrics.queue_wait_ns_sum / 1e9 / runtime.metrics.queue_wait_count : 0.0) << "\n"
            << "neurx_active_requests " << runtime.metrics.active_requests << "\n"
            << "neurx_queued_requests " << runtime.scheduler.queued() << "\n"
            << "neurx_prompt_tokens_total " << runtime.metrics.prompt_tokens << "\n"
            << "neurx_generated_tokens_total " << runtime.metrics.generated_tokens << "\n"
            << "neurx_model_load_count " << runtime.metrics.model_load_count << "\n";
    send_all(fd, http_response(200, "OK", "text/plain; version=0.0.4", metrics.str()));
  } else if (method == "POST" && target.rfind("/v1/requests/", 0) == 0 &&
             target.size() > 20 && target.compare(target.size() - 7, 7, "/cancel") == 0) {
    const auto id = target.substr(13, target.size() - 20);
    const bool accepted = valid_request_id(id) && runtime.cancel_request(*owner, id);
    if (accepted) send_all(fd, http_response(202, "Accepted", "application/json", json{{"id",id},{"status","cancel_requested"}}.dump()));
    else send_all(fd, http_response(404, "Not Found", "application/json", openai_error("request not found or already finished", "not_found", 404)));
  } else if (method == "POST" && target == "/v1/chat/completions") {
    static std::atomic<uint64_t> identity_sequence{0};
    std::string request_id;
    try {
      auto id = request_header(raw, "x-neurx-request-id");
      if (id && !valid_request_id(*id)) throw std::invalid_argument("invalid request id");
      request_id = id ? *id : "auto-" + std::to_string(++identity_sequence);
    } catch (const std::invalid_argument& error) {
      send_all(fd, http_response(400, "Bad Request", "application/json", openai_error(error.what(), "invalid_request_error", 400)));
      neurx_net_close(fd); return;
    }
    auto context = std::make_shared<RequestContext>(*owner, request_id);
    context->lifecycle.transition(RequestLifecycle::State::AUTHENTICATED);
    if (!runtime.register_request(context)) {
      send_all(fd, http_response(409, "Conflict", "application/json", openai_error("request id already active", "request_id_conflict", 409)));
      neurx_net_close(fd); return;
    }
    struct Unregister { Runtime& runtime; std::shared_ptr<RequestContext> context; ~Unregister() { runtime.unregister_request(context); } } unregister{runtime,context};
    static std::atomic<uint64_t> sequence{0};
    const auto request_number = ++sequence;
    increment(runtime.metrics, runtime.metrics.requests_total);
    context->lifecycle.transition(RequestLifecycle::State::QUEUED);
    const auto queue_enter = std::chrono::steady_clock::now();
    auto admission = runtime.scheduler.acquire(
        std::chrono::milliseconds(runtime.config.queue_timeout_ms),
        [fd, context] {
          if (neurx_net_has_error(fd)) context->lifecycle.cancel(context->owner);
          return context->lifecycle.cancellation_pending();
        });
    // Resolve timeout/full/shutdown and explicit cancellation under the same
    // registry lock used by cancel_request, before emitting a terminal reply.
    if (admission != RequestScheduler::Result::acquired &&
        admission != RequestScheduler::Result::cancelled &&
        !runtime.complete_request(context, RequestLifecycle::State::FAILED))
      admission = RequestScheduler::Result::cancelled;
    const auto queue_end = std::chrono::steady_clock::now();
    const auto queue_ns = static_cast<uint64_t>(std::chrono::duration_cast<std::chrono::nanoseconds>(queue_end - queue_enter).count());
    {
      std::lock_guard<std::mutex> lock(runtime.metrics.mutex);
      ++runtime.metrics.queue_wait_count;
      runtime.metrics.queue_wait_ns_sum += queue_ns;
      runtime.metrics.queue_wait_ns_max = std::max(runtime.metrics.queue_wait_ns_max, queue_ns);
    }
    if (admission != RequestScheduler::Result::acquired) {
      increment(runtime.metrics, runtime.metrics.requests_failed);
      if (admission == RequestScheduler::Result::cancelled) {
        context->lifecycle.transition(RequestLifecycle::State::CANCELLED);
        increment(runtime.metrics, runtime.metrics.requests_cancelled);
        const bool explicit_cancel = context->cancel_requested_ms.load() != 0;
        request_log("request=", request_number, " request_id=", context->id,
                    " cancelled reason=", (explicit_cancel ? "explicit" : "socket_error"),
                    " phase=queued cancel_requested_ms=", context->cancel_requested_ms.load(),
                    " cancel_completed_ms=", neurx_net_monotonic_ms());
        if (explicit_cancel) {
          try { send_all(fd, http_response(409, "Conflict", "application/json", openai_error("request cancelled", "request_cancelled", 409))); } catch (...) {}
        }
        neurx_net_close(fd);
        return;
      }
      const bool full = admission == RequestScheduler::Result::full;
      const bool timeout = admission == RequestScheduler::Result::timeout;
      const int status = full ? 429 : (timeout ? 408 : 503);
      send_all(fd, http_response(status, full ? "Too Many Requests" : (timeout ? "Request Timeout" : "Service Unavailable"), "application/json",
                                  openai_error(full ? "request queue is full" : (timeout ? "request queue timeout" : "server shutting down"), full ? "queue_full" : (timeout ? "queue_timeout" : "server_shutdown"), status)));
      neurx_net_close(fd);
      return;
    }
    if (!context->lifecycle.transition(RequestLifecycle::State::RUNNING)) {
      runtime.scheduler.release();
      context->lifecycle.transition(RequestLifecycle::State::CANCELLED);
      neurx_net_close(fd);
      return;
    }
    struct Release { RequestScheduler& scheduler; ~Release() { scheduler.release(); } } release{runtime.scheduler};
    const auto queue_start = std::chrono::steady_clock::now();
    request_log("request=", request_number, " queue_enter_ms=",
                std::chrono::duration_cast<std::chrono::milliseconds>(queue_enter.time_since_epoch()).count(),
                " queue_start_ms=", std::chrono::duration_cast<std::chrono::milliseconds>(queue_start.time_since_epoch()).count());
    {
      std::lock_guard<std::mutex> lock(runtime.metrics.mutex);
      runtime.metrics.active_requests = 1;
    }
    struct ClearActive {
      Metrics& metrics;
      ~ClearActive() { std::lock_guard<std::mutex> lock(metrics.mutex); metrics.active_requests = 0; }
    } clear_active{runtime.metrics};
    bool stream_started = false;
    bool model_touched = false;
    bool lease_failure = false;
    struct ReleaseModelReference {
      std::shared_ptr<RequestContext> context;
      bool acquired = false;
#ifdef NEURX_TEST_FAILURE_INJECTION
      bool inject_release_failure = false;
#endif
      bool release() {
        if (!acquired) return true;
        bool released = false;
#ifdef NEURX_TEST_FAILURE_INJECTION
        if (!inject_release_failure)
#endif
          released = context->resources.release(context->id, "model-session-reference");
        request_log("resource timestamp_ms=", neurx_net_monotonic_ms(), " request_id=", context->id, " owner=", context->owner, " session=shared-model-session resource_id=model-session-reference type=MODEL_SESSION_REFERENCE event=", released ? "RELEASED" : "RELEASE_ERROR");
        // Never retry a failed accounting release: the session is quarantined,
        // and the outstanding entry remains available for diagnostics.
        acquired = false;
        return released;
      }
      ~ReleaseModelReference() { if (acquired) release(); }
    } model_reference{context};
    auto check_cancelled = [fd, context] {
      if (neurx_net_has_error(fd)) context->lifecycle.cancel(context->owner);
#ifdef NEURX_GLM47_CPU
      if (!g_running) context->lifecycle.cancel(context->owner);
#endif
      if (context->lifecycle.cancellation_pending()) throw RequestCancelled();
    };
#ifndef NEURX_GLM47_CPU
    auto authorize_attention = [context] {
      if (!context->lifecycle.try_authorize_submission()) throw RequestCancelled();
    };
    neurx::cuda::hybrid::ScopedAttentionCancellation attention_cancellation(check_cancelled, authorize_attention);
#endif
    auto release_session = [&](bool quarantine) {
      if (!model_touched) return true;
      if (quarantine) runtime.health.quarantine();
      const bool released = model_reference.release();
      if (!released) { lease_failure = true; runtime.health.quarantine(); }
      if (!quarantine && released && !runtime.health.release()) {
        lease_failure = true;
        runtime.health.quarantine();
        model_touched = false;
        return false;
      }
      model_touched = false;
      return released;
    };
    struct LeaseCleanup {
      std::function<bool(bool)> release;
      ~LeaseCleanup() { release(true); }
    } lease_cleanup{release_session};
    auto fail_request = [&] {
      std::lock_guard<std::mutex> lock(runtime.requests_mutex);
      if (context->lifecycle.cancellation_pending() && !model_touched && !lease_failure) return false;
      release_session(true);
      return context->lifecycle.transition(RequestLifecycle::State::FAILED);
    };
    auto complete = [&] {
      // The registry lock prevents cancellation between releasing the lease and
      // deciding the terminal state.
      std::lock_guard<std::mutex> lock(runtime.requests_mutex);
      if (context->lifecycle.cancellation_pending()) throw RequestCancelled();
      if (!release_session(false)) throw std::runtime_error("session reference release failed");
      if (!context->lifecycle.transition(RequestLifecycle::State::COMPLETED)) throw RequestCancelled();
    };
    auto finish_cancel = [&] {
      if (!context->lifecycle.cancel(context->owner)) return;
      increment(runtime.metrics, runtime.metrics.requests_failed);
      bool cleanup_ok = true;
      if (model_touched) {
        if (!runtime.health.begin_reset()) cleanup_ok = false;
        else {
          try {
            std::lock_guard<std::mutex> model_lock(runtime.model_mutex);
#ifdef NEURX_TEST_FAILURE_INJECTION
            if (std::getenv("NEURX_TEST_CANCEL_RESET_FAILURE"))
              throw std::runtime_error("injected cancellation reset failure");
#endif
#ifdef NEURX_TEST_FAILURE_INJECTION
            if (std::getenv("NEURX_TEST_CANCEL_SYNC_FAILURE")) neurx_test_arm_reset_sync_failure();
            if (const char* barrier = std::getenv("NEURX_TEST_CLEANUP_BARRIER")) {
              request_log("test_cleanup_barrier_entered");
              std::ifstream release(barrier);
              char token = 0;
              if (!release.get(token)) throw std::runtime_error("test cleanup barrier failed");
              request_log("test_cleanup_barrier_released");
            }
#endif
#ifndef NEURX_GLM47_CPU
            runtime.model->reset();
#endif
            if (!runtime.health.reset_succeeded()) throw std::logic_error("invalid reset completion");
          } catch (const std::exception& error) {
            cleanup_ok = false;
            runtime.health.quarantine();
            request_log("request=", request_number, " cancel_reset_failed=", error.what());
          } catch (...) {
            cleanup_ok = false;
            runtime.health.quarantine();
            request_log("request=", request_number, " cancel_reset_failed=unknown");
          }
        }
#ifdef NEURX_TEST_FAILURE_INJECTION
        if (std::getenv("NEURX_TEST_CANCEL_RELEASE_FAILURE"))
          model_reference.inject_release_failure = true;
#endif
        if (!release_session(!cleanup_ok)) cleanup_ok = false;
      }
      if (cleanup_ok) increment(runtime.metrics, runtime.metrics.requests_cancelled);
      context->lifecycle.transition(cleanup_ok ? RequestLifecycle::State::CANCELLED : RequestLifecycle::State::FAILED);
      const bool explicit_cancel = context->cancel_requested_ms.load() != 0;
      request_log("request=", request_number, " request_id=", context->id,
                  " cancellation_result=", (cleanup_ok ? "cancelled" : "cleanup_failed"),
                  " cancel_requested_ms=", context->cancel_requested_ms.load(),
                  " cancel_completed_ms=", neurx_net_monotonic_ms());
      if (explicit_cancel) {
        try {
          const auto error = cleanup_ok ? openai_error("request cancelled", "request_cancelled", 409)
                                        : openai_error("cancellation cleanup failed; session quarantined", "cancellation_cleanup_failed", 500);
          if (stream_started) send_all(fd, "data: " + error + "\n\ndata: [DONE]\n\n");
          else send_all(fd, http_response(cleanup_ok ? 409 : 500, cleanup_ok ? "Conflict" : "Internal Server Error", "application/json", error));
        } catch (...) {}
      }
    };
    try {
      check_cancelled();
      json request = json::parse(body);
      if (!request.is_object()) throw std::invalid_argument("request must be an object");
      static const std::set<std::string> allowed_fields = {
          "model", "messages", "temperature", "top_p", "max_tokens",
          "max_completion_tokens", "stream", "stop"};
      for (auto it = request.begin(); it != request.end(); ++it)
        if (!allowed_fields.count(it.key()))
          throw std::invalid_argument("unsupported parameter: " + it.key());
      if (!request.contains("messages") || !request["messages"].is_array() || request["messages"].empty())
        throw std::invalid_argument("messages must be a non-empty array");
      std::string model = request.value("model", runtime.config.served_model);
      if (model != runtime.config.served_model)
        throw std::invalid_argument("model not found");
#ifndef NEURX_GLM47_CPU
      if (request.value("temperature", 0.0) != 0.0)
        throw std::invalid_argument("unsupported parameter: temperature (only 0 is supported)");
      if (request.contains("top_p") && request["top_p"].get<double>() != 1.0)
        throw std::invalid_argument("unsupported parameter: top_p (only 1 is supported)");
      if (request.contains("top_k"))
        throw std::invalid_argument("unsupported parameter: top_k");
#endif
      int max_tokens = request.value("max_tokens", request.value("max_completion_tokens", 32));
      if (max_tokens < 1 || max_tokens > runtime.config.max_tokens_limit)
        throw std::invalid_argument("max_tokens must be between 1 and " + std::to_string(runtime.config.max_tokens_limit));

      check_cancelled();
      if (!runtime.ensure_model()) {
        if (!runtime.complete_request(context, RequestLifecycle::State::FAILED)) throw RequestCancelled();
        increment(runtime.metrics, runtime.metrics.requests_failed);
        const auto state = runtime.health.state();
        const bool quarantined = state == SessionHealth::State::QUARANTINED;
        const std::string detail = state == SessionHealth::State::FAILED && !runtime.model_error.empty()
            ? "model not ready: " + runtime.model_error
            : std::string("model session ") + SessionHealth::name(state);
        send_all(fd, http_response(503, "Service Unavailable", "application/json",
                                    openai_error(detail, quarantined ? "session_quarantined" : "model_not_ready", 503)));
      } else {
#ifdef NEURX_GLM47_CPU
        std::lock_guard<std::mutex> model_lock(runtime.model_mutex);
        std::vector<neurx::glm47::ChatMessage> messages;
        for (const auto& item : request.at("messages")) {
          if (!item.is_object() || !item.contains("role") || !item["role"].is_string() ||
              !item.contains("content") || !item["content"].is_string())
            throw std::invalid_argument("messages require string role and content");
          auto role = item.at("role").get<std::string>();
          if (role != "system" && role != "user" && role != "assistant")
            throw std::invalid_argument("unsupported message role");
          messages.push_back({role, item.at("content").get<std::string>()});
        }
        if (request.contains("stop")) throw std::invalid_argument("stop is not supported by GLM CPU");
        neurx::glm47::GenerationOptions options;
        options.max_tokens = static_cast<size_t>(max_tokens);
        options.sampling.temperature = request.value("temperature", 0.0f);
        options.sampling.top_p = request.value("top_p", 1.0f);
        neurx::glm47::validate_sampling_config(options.sampling);
        bool stream = request.value("stream", false);
        int64_t created = std::chrono::duration_cast<std::chrono::seconds>(std::chrono::system_clock::now().time_since_epoch()).count();
        std::string id = "chatcmpl-neurx-" + std::to_string(request_number);
        neurx::serving::Utf8Chunks utf8;
        if (stream) {
          send_all(fd, "HTTP/1.1 200 OK\r\nContent-Type: text/event-stream\r\nCache-Control: no-cache\r\nConnection: close\r\nX-Accel-Buffering: no\r\n\r\n");
          stream_started = true;
          json role_chunk{{"id",id},{"object","chat.completion.chunk"},{"created",created},{"model",model},
            {"choices",json::array({{{"index",0},{"delta",{{"role","assistant"}}},{"finish_reason",nullptr}}})}};
          send_all(fd, "data: " + role_chunk.dump() + "\n\n");
        }
        check_cancelled();
        auto result = neurx::glm47::generate(*runtime.glm_model, *runtime.glm_tokenizer, messages, options,
          [&](const char* phase, size_t, int32_t token, double) {
            check_cancelled();
            if (std::strcmp(phase, "sample") == 0)
              request_log("request=", request_number, " sample_token=", token, " time_ms=", neurx_net_monotonic_ms());
            if (stream && std::strcmp(phase, "sample") == 0) {
              auto piece = utf8.append(runtime.glm_tokenizer->decode({token}, true));
              if (!piece.empty()) {
                json chunk{{"id",id},{"object","chat.completion.chunk"},{"created",created},{"model",model},
                  {"choices",json::array({{{"index",0},{"delta",{{"content",piece}}},{"finish_reason",nullptr}}})}};
                send_all(fd, "data: " + chunk.dump() + "\n\n");
              }
            }
          });
        if (stream) utf8.finish();
        check_cancelled();
        std::string finish = result.stop_reason == "eos" ? "stop" : "length";
        if (stream) {
          complete();
          json chunk{{"id",id},{"object","chat.completion.chunk"},{"created",created},{"model",model},
            {"choices",json::array({{{"index",0},{"delta",json::object()},{"finish_reason",finish}}})}};
          send_all(fd, "data: " + chunk.dump() + "\n\ndata: [DONE]\n\n");
        } else {
          json response{{"id",id},{"object","chat.completion"},{"created",created},{"model",model},
            {"choices",json::array({{{"index",0},{"message",{{"role","assistant"},{"content",result.text}}},{"finish_reason",finish}}})},
            {"usage",{{"prompt_tokens",result.prompt_ids.size()},{"completion_tokens",result.generated_ids.size()},
              {"total_tokens",result.prompt_ids.size()+result.generated_ids.size()}}}};
          const auto payload = response.dump();
          complete();
          send_all(fd, http_response(200, "OK", "application/json", payload));
        }
        { std::lock_guard<std::mutex> lock(runtime.metrics.mutex);
          runtime.metrics.prompt_tokens += result.prompt_ids.size(); runtime.metrics.generated_tokens += result.generated_ids.size(); }
#else
        check_cancelled();
        std::lock_guard<std::mutex> model_lock(runtime.model_mutex);
        if (!runtime.health.acquire()) throw std::runtime_error("model session unavailable");
        model_touched = true;
        if (!context->resources.acquire({context->id, context->owner, "shared-model-session", context->id}, "model-session-reference", "MODEL_SESSION_REFERENCE"))
          throw std::logic_error("duplicate model session reference");
        request_log("resource timestamp_ms=", neurx_net_monotonic_ms(), " request_id=", context->id, " owner=", context->owner, " session=shared-model-session resource_id=model-session-reference type=MODEL_SESSION_REFERENCE event=ACQUIRED");
        model_reference.acquired = true;
        if (!runtime.health.begin_reset()) throw std::logic_error("invalid session reset transition");
        try {
          runtime.model->reset();
          if (!runtime.health.reset_succeeded()) throw std::logic_error("invalid reset completion");
        } catch (...) {
          runtime.health.quarantine();
          throw;
        }
        std::vector<neurx::cuda::hybrid::Qwen35ImageSpan> images;
        bool multimodal = false;
        for (const auto& message : request.at("messages")) {
          if (message.contains("content") && message["content"].is_array()) {
            multimodal = true;
            break;
          }
        }
        auto prompt = multimodal ? runtime.build_prompt_and_images(request, images)
                                 : runtime.build_prompt(request);
        if (prompt.size() + static_cast<size_t>(max_tokens) > 2048)
          throw std::invalid_argument("prompt plus generation exceeds model context");
        auto eos = runtime.eos_tokens();
        std::vector<std::string> stop;
        if (request.contains("stop")) {
          if (request["stop"].is_string()) stop.push_back(request["stop"].get<std::string>());
          else if (request["stop"].is_array()) stop = request["stop"].get<std::vector<std::string>>();
          else throw std::invalid_argument("stop must be a string or array");
        }
        check_cancelled();
        auto logits = images.empty()
            ? runtime.model->prefill(prompt)
            : runtime.model->prefill_images(prompt, images);
        check_cancelled();
        request_log("request=", request_number, " first_token_ready_ms=", neurx_net_monotonic_ms());
        bool stream = request.value("stream", false);
        std::vector<int32_t> generated;
        std::string generated_text;
        std::string finish_reason = "stop";
        int64_t created = std::chrono::duration_cast<std::chrono::seconds>(
            std::chrono::system_clock::now().time_since_epoch()).count();
        std::string id = "chatcmpl-neurx-" + std::to_string(request_number);

        if (stream) {
          std::string header = "HTTP/1.1 200 OK\r\n"
                               "Content-Type: text/event-stream\r\n"
                               "Cache-Control: no-cache\r\n"
                               "Connection: close\r\n"
                               "X-Accel-Buffering: no\r\n\r\n";
          send_all(fd, header);
          stream_started = true;
          json role_chunk{{"id",id},{"object","chat.completion.chunk"},{"created",created},{"model",model},
                          {"choices",json::array({{{"index",0},{"delta",{{"role","assistant"}}},{"finish_reason",nullptr}}})}};
          send_all(fd, "data: " + role_chunk.dump() + "\n\n");
          for (int step = 0; step < max_tokens; ++step) {
            check_cancelled();
            int32_t token = runtime.greedy(logits);
            bool eos_found = std::find(eos.begin(), eos.end(), token) != eos.end();
            if (eos_found) { finish_reason = "stop"; break; }
            std::string piece = runtime.decode_one(token);
            generated.push_back(token);
            generated_text += piece;
            bool stopped = false;
            for (const auto& value : stop) if (!value.empty() && generated_text.find(value) != std::string::npos) stopped = true;
            if (stopped) { finish_reason = "stop"; break; }
            json chunk{{"id",id},{"object","chat.completion.chunk"},{"created",created},{"model",model},
                       {"choices",json::array({{{"index",0},{"delta",{{"content",piece}}},{"finish_reason",nullptr}}})}};
            send_all(fd, "data: " + chunk.dump() + "\n\n");
            if (step + 1 < max_tokens) logits = runtime.model->decode(token);
          }
          if (generated.size() >= static_cast<size_t>(max_tokens) && finish_reason == "stop")
            finish_reason = "length";
          check_cancelled();
          complete();
          json final_chunk{{"id",id},{"object","chat.completion.chunk"},{"created",created},{"model",model},
                           {"choices",json::array({{{"index",0},{"delta",json::object()},{"finish_reason",finish_reason}}})}};
          send_all(fd, "data: " + final_chunk.dump() + "\n\ndata: [DONE]\n\n");
        } else {
          for (int step = 0; step < max_tokens; ++step) {
            check_cancelled();
            int32_t token = runtime.greedy(logits);
            if (std::find(eos.begin(), eos.end(), token) != eos.end()) { finish_reason = "stop"; break; }
            std::string piece = runtime.decode_one(token);
            generated.push_back(token);
            generated_text += piece;
            bool stopped = false;
            for (const auto& value : stop) if (!value.empty() && generated_text.find(value) != std::string::npos) stopped = true;
            if (stopped) { finish_reason = "stop"; break; }
            if (step + 1 < max_tokens) logits = runtime.model->decode(token);
          }
          if (generated.size() >= static_cast<size_t>(max_tokens) && finish_reason == "stop")
            finish_reason = "length";
          check_cancelled();
          complete();
          json response{
            {"id",id},{"object","chat.completion"},{"created",created},{"model",model},
            {"choices",json::array({{{"index",0},{"message",{{"role","assistant"},{"content",generated_text}}},
                                     {"finish_reason",finish_reason}}})},
            {"usage",{{"prompt_tokens",prompt.size()},{"completion_tokens",generated.size()},
                      {"total_tokens",prompt.size()+generated.size()}}}
          };
          send_all(fd, http_response(200, "OK", "application/json", response.dump()));
        }
        {
          std::lock_guard<std::mutex> lock(runtime.metrics.mutex);
          runtime.metrics.prompt_tokens += prompt.size();
          runtime.metrics.generated_tokens += generated.size();
        }
#endif
      }
    } catch (const RequestCancelled&) {
      finish_cancel();
    } catch (const json::exception& error) {
      if (!fail_request()) {
        if (context->lifecycle.cancellation_pending()) finish_cancel();
      }
      else {
        increment(runtime.metrics, runtime.metrics.requests_failed);
        if (!stream_started) send_all(fd, http_response(400, "Bad Request", "application/json",
                                    openai_error(error.what(), "invalid_request_error", 400)));
#ifdef NEURX_GLM47_CPU
        else send_all(fd, "data: " + openai_error(error.what(), "invalid_request_error", 400) + "\n\ndata: [DONE]\n\n");
#endif
      }
    } catch (const std::invalid_argument& error) {
      if (!fail_request()) {
        if (context->lifecycle.cancellation_pending()) finish_cancel();
      }
      else {
        increment(runtime.metrics, runtime.metrics.requests_failed);
        if (!stream_started) send_all(fd, http_response(400, "Bad Request", "application/json",
                                    openai_error(error.what(), "invalid_request_error", 400)));
#ifdef NEURX_GLM47_CPU
        else send_all(fd, "data: " + openai_error(error.what(), "invalid_request_error", 400) + "\n\ndata: [DONE]\n\n");
#endif
      }
    } catch (const std::exception& error) {
      if (!fail_request()) {
        if (context->lifecycle.cancellation_pending()) finish_cancel();
      }
      else {
        increment(runtime.metrics, runtime.metrics.requests_failed);
        try {
          if (!stream_started) send_all(fd, http_response(500, "Internal Server Error", "application/json",
                                     openai_error(error.what(), "inference_error", 500)));
#ifdef NEURX_GLM47_CPU
          else send_all(fd, "data: " + openai_error(error.what(), "inference_error", 500) + "\n\ndata: [DONE]\n\n");
#endif
        } catch (...) {}
      }
    }
    request_log("request=", request_number, " finish_ms=", neurx_net_monotonic_ms());
  } else {
    increment(runtime.metrics, runtime.metrics.requests_failed);
    send_all(fd, http_response(404, "Not Found", "application/json",
                                openai_error("route not found", "not_found", 404)));
  }
  neurx_net_close(fd);
}
}

int main(int argc, char** argv) {
  std::signal(SIGINT, handle_signal);
  std::signal(SIGTERM, handle_signal);
  try {
    Config config = parse_args(argc, argv);
    Runtime runtime(config);
    int listener = neurx_net_listen(config.host.c_str(), config.port, 128);
    if (listener < 0) {
      std::cerr << "NeurX serve: listen failed: " << -listener << "\n";
      return 1;
    }
    std::cout << "NeurX OpenAI-compatible server listening on http://" << config.host << ":" << config.port << "\n";
    std::cout << "model=" << config.served_model << " native_path=" << config.model << "\n";
    std::vector<std::pair<std::thread, std::shared_ptr<std::atomic<bool>>>> workers;
    while (g_running) {
      for (auto it = workers.begin(); it != workers.end();) {
        if (it->second->load()) { it->first.join(); it = workers.erase(it); }
        else ++it;
      }
      int ready = neurx_net_poll(listener, NEURX_POLL_READ, 250);
      if (!(ready & NEURX_POLL_READ)) continue;
      int fd = neurx_net_accept(listener);
      if (fd < 0) continue;
      auto done = std::make_shared<std::atomic<bool>>(false);
      workers.emplace_back(std::thread([fd, &runtime, done] {
        try { handle_client(fd, runtime); }
        catch (...) { neurx_net_close(fd); }
        *done = true;
      }), done);
    }
    neurx_net_close(listener);
    runtime.scheduler.shutdown();
    request_log("shutdown_scheduler_stopped");
    for (auto& worker : workers) worker.first.join();
    request_log("shutdown_workers_joined");
    return 0;
  } catch (const std::exception& error) {
    std::cerr << "NeurX serve: " << error.what() << "\n";
    return 2;
  }
}
