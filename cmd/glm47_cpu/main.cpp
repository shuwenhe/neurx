#include "../../src/runtime/model/glm47/generation.h"
#include <openssl/sha.h>
#include <chrono>
#include <iomanip>
#include <iostream>
#include <sstream>
int main(int argc,char**argv){try{
 if(argc!=4 && argc!=5){std::cerr<<"usage: glm47_cpu MODEL.gguf PROMPT MAX_TOKENS [SYSTEM_PROMPT]\n";return 2;}
 auto begin=std::chrono::steady_clock::now();neurx::glm47::GgufReader reader(argv[1]);std::string templ=reader.string_value("tokenizer.chat_template");unsigned char digest[SHA256_DIGEST_LENGTH];SHA256(reinterpret_cast<const unsigned char*>(templ.data()),templ.size(),digest);std::ostringstream hex;for(unsigned char b:digest)hex<<std::hex<<std::setw(2)<<std::setfill('0')<<unsigned(b);if(hex.str()!="d63ad536c3c81880043e22ec7fd08db42b4d8fb7c89c7138bc562bfa25281375")throw std::runtime_error("unsupported chat template");
 neurx::glm47::GlmTokenizer tok(reader);neurx::glm47::GlmCpuModel model(argv[1]);auto ready=std::chrono::steady_clock::now();neurx::glm47::GenerationOptions o;o.max_tokens=std::stoul(argv[3]);std::cerr<<"initialization_ms="<<std::chrono::duration<double,std::milli>(ready-begin).count()<<'\n';
 std::vector<neurx::glm47::ChatMessage> messages;if(argc==5)messages.push_back({"system",argv[4]});messages.push_back({"user",argv[2]});
 auto result=neurx::glm47::generate(model,tok,messages,o,[](const char* phase,size_t i,int32_t id,double ms){std::cerr<<phase<<" index="<<i<<" token="<<id<<" ms="<<ms<<std::endl;});
 std::cout<<"model="<<argv[1]<<"\nprompt="<<argv[2]<<"\nsystem="<<(argc==5?argv[4]:"")<<"\nserialized_prompt="<<result.prompt<<"\nprompt_ids=";for(size_t i=0;i<result.prompt_ids.size();i++)std::cout<<(i?",":"")<<result.prompt_ids[i];std::cout<<"\ngenerated_ids=";for(size_t i=0;i<result.generated_ids.size();i++)std::cout<<(i?",":"")<<result.generated_ids[i];std::cout<<"\nstop="<<result.stop_reason<<"\noutput="<<result.text<<"\ntokenizer_ms="<<result.tokenize_ms<<"\nkv_bytes="<<result.kv_bytes<<'\n';
 }catch(const std::exception&e){std::cerr<<e.what()<<'\n';return 1;}}
