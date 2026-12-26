#include "../../src/runtime/model/glm47/generation_gpu.h"
#include <algorithm>
#include <iostream>
#include <stdexcept>
#include <vector>
using namespace neurx::glm47;
struct Case {const char* name; std::vector<ChatMessage> messages; size_t limit;};
int main(int argc, char** argv) { try {
 if(argc<2||argc>3){std::cerr<<"usage: parity_test MODEL.gguf [CASE]\n";return 2;}
 GgufReader reader(argv[1]); GlmTokenizer tokenizer(reader); GlmCpuModel model(argv[1]);
 const std::vector<Case> cases={
  {"chinese",{{"user","你好"}},2}, {"english",{{"user","Hello!"}},2},
  {"mixed",{{"user","你好, AI!"}},2}, {"empty",{{"user",""}},1},
  {"unicode",{{"user","✨标点!?"}},1}, {"system",{{"system","Answer briefly."},{"user","Hi"}},1},
  {"two_systems",{{"system","Be concise."},{"system","Answer in English."},{"user","Hi"}},1},
  {"long",{{"user","Please read this passage carefully and respond briefly: The quick brown fox walks through a quiet garden while the morning sun rises over the distant hills. Explain what happens in one sentence."}},1}
 };
 bool ran=false; for(const auto& c:cases){ if(argc==3 && std::string(argv[2])!=c.name)continue; ran=true; GenerationOptions opts; opts.max_tokens=c.limit;
  auto cpu=generate(model,tokenizer,c.messages,opts); auto gpu=generate_gpu(argv[1],c.messages,opts);
  if(cpu.prompt!=gpu.prompt||cpu.prompt_ids!=gpu.prompt_ids||cpu.generated_ids!=gpu.generated_ids||cpu.stop_reason!=gpu.stop_reason||cpu.text!=gpu.text) throw std::runtime_error(std::string(c.name)+" CPU/GPU mismatch");
  if(std::any_of(gpu.generated_ids.begin(),gpu.generated_ids.end(),[&](int32_t id){return id<0||size_t(id)>=tokenizer.vocab_size();}))throw std::runtime_error(std::string(c.name)+" invalid token");
  std::cout<<"PASS "<<c.name<<" prompt_tokens="<<gpu.prompt_ids.size()<<" generated="<<gpu.generated_ids.size()<<" stop="<<gpu.stop_reason<<"\nprompt_ids=";for(auto id:gpu.prompt_ids)std::cout<<id<<",";std::cout<<"\ngenerated_ids=";for(auto id:gpu.generated_ids)std::cout<<id<<",";std::cout<<"\ntext="<<gpu.text<<"\n"<<std::flush;
 }
 if(!ran)throw std::invalid_argument("unknown case"); return 0;
 }catch(const std::exception& e){std::cerr<<"FAIL "<<e.what()<<'\n';return 1;}}
