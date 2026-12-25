#include "generation.h"
#include <chrono>
#include <stdexcept>
namespace neurx::glm47 {
GenerationResult generate(GlmCpuModel& model,const GlmTokenizer& tok,const std::vector<ChatMessage>& messages,const GenerationOptions& opts,const GenerationProgress& progress){
 if(!opts.max_tokens || opts.max_tokens>4096 || messages.empty())throw std::invalid_argument("invalid generation request");
 validate_sampling_config(opts.sampling);
 GenerationResult result;auto start=std::chrono::steady_clock::now();result.prompt=render_chat(messages,true,opts.enable_thinking);result.prompt_ids=tok.encode(result.prompt);result.tokenize_ms=std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-start).count();if(result.prompt_ids.empty() || result.prompt_ids.size()>SIZE_MAX-opts.max_tokens)throw std::invalid_argument("invalid prompt length");
 auto session=model.create_session(result.prompt_ids.size()+opts.max_tokens,opts.kv_budget_bytes);result.kv_bytes=session->kv_bytes();std::vector<float> logits;std::vector<int32_t> history=result.prompt_ids;
 for(size_t i=0;i<result.prompt_ids.size();i++){auto t=std::chrono::steady_clock::now();logits=session->forward(static_cast<uint32_t>(result.prompt_ids[i]));double ms=std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-t).count();result.prefill_ms.push_back(ms);if(progress)progress("prefill",i,result.prompt_ids[i],ms);}
 std::vector<uint8_t> allowed(tok.vocab_size(),1);for(size_t i=0;i<allowed.size();i++)if(tok.is_unused(i) || (tok.is_control(i) && i!=154820 && i!=154827 && i!=154829))allowed[i]=0;Sampler sampler(opts.seed);
 for(size_t i=0;i<opts.max_tokens;i++){int32_t id=sampler.select(logits,history,allowed,opts.sampling);result.generated_ids.push_back(id);history.push_back(id);if(progress)progress("sample",i,id,0);if(id==154820 || id==154827 || id==154829){result.stop_reason="eos";break;}if(i+1==opts.max_tokens){result.stop_reason="max_tokens";break;}auto t=std::chrono::steady_clock::now();logits=session->forward(static_cast<uint32_t>(id));double ms=std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-t).count();result.decode_ms.push_back(ms);if(progress)progress("decode",i,id,ms);}
 result.text=tok.decode(result.generated_ids,true);return result;
}
}
