#pragma once
#include <nlohmann/json.hpp>
#include <cstdint>
#include <optional>
#include <string>

struct Qwen35Status {
  uint64_t session_id=0, session_generation=0, request_id=0;
  uint64_t vision_tokens=0, context_tokens=0, generated_tokens=0, vision_encoder_calls=0;
  std::optional<int> image_height, image_width;
  std::optional<uint64_t> gpu_memory_free, gpu_memory_total, cpu_rss;
  std::optional<double> last_ttft_ms, last_decode_tps;
  std::optional<std::string> last_finish_reason;
  nlohmann::json json() const {
    nlohmann::json j={{"model_loaded",true},{"session_id",session_id},{"session_generation",session_generation},
      {"request_id",request_id},{"current_image_hash",nullptr},{"image_height",nullptr},{"image_width",nullptr},
      {"vision_tokens",vision_tokens},{"context_tokens",context_tokens},{"generated_tokens",generated_tokens},
      {"kv_cache_valid_tokens",nullptr},{"kv_cache_capacity",nullptr},{"kv_cache_allocated_bytes",nullptr},
      {"vision_encoder_calls",vision_encoder_calls},{"vision_cache_hits",nullptr},{"vision_cache_misses",nullptr},
      {"gpu_memory_free",nullptr},{"gpu_memory_total",nullptr},{"process_gpu_memory",nullptr},{"cpu_rss",nullptr},
      {"last_ttft_ms",nullptr},{"last_decode_tps",nullptr},{"last_finish_reason",nullptr}};
    if(image_height)j["image_height"]=*image_height;if(image_width)j["image_width"]=*image_width;
    if(gpu_memory_free)j["gpu_memory_free"]=*gpu_memory_free;if(gpu_memory_total)j["gpu_memory_total"]=*gpu_memory_total;
    if(cpu_rss)j["cpu_rss"]=*cpu_rss;if(last_ttft_ms)j["last_ttft_ms"]=*last_ttft_ms;
    if(last_decode_tps)j["last_decode_tps"]=*last_decode_tps;if(last_finish_reason)j["last_finish_reason"]=*last_finish_reason;
    return j;
  }
};
