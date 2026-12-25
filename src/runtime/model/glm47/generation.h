#pragma once
#include "chat_template.h"
#include "model_cpu.h"
#include "sampling.h"
#include "tokenizer.h"
#include <functional>
namespace neurx::glm47 {
struct GenerationOptions {size_t max_tokens=16;size_t kv_budget_bytes=512u*1024u*1024u;bool enable_thinking=false;uint64_t seed=0;SamplingConfig sampling;};
struct GenerationResult {std::string prompt,text,stop_reason;std::vector<int32_t> prompt_ids,generated_ids;std::vector<double> prefill_ms,decode_ms;double tokenize_ms=0;size_t kv_bytes=0;};
using GenerationProgress=std::function<void(const char* phase,size_t index,int32_t token,double milliseconds)>;
GenerationResult generate(GlmCpuModel&,const GlmTokenizer&,const std::vector<ChatMessage>&,const GenerationOptions&,const GenerationProgress& progress={});
}
