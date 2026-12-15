#include "backend/platform/cuda/qwen35_status.h"
#include <cassert>
int main() {
  Qwen35Status status;
  status.session_id=42; status.session_generation=2; status.request_id=3;
  status.vision_tokens=64; status.context_tokens=12;
  auto j=status.json();
  assert(j.at("model_loaded")==true && j.at("session_id")==42);
  assert(j.at("session_generation")==2 && j.at("request_id")==3);
  assert(j.at("vision_tokens")==64 && j.at("context_tokens")==12);
  assert(j.at("kv_cache_valid_tokens").is_null());
  assert(j.at("gpu_memory_total").is_null());
  assert(j.at("last_finish_reason").is_null());
}
