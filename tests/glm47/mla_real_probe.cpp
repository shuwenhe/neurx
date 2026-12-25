#include "../../src/runtime/model/glm47/gguf_reader.h"
#include "../../src/runtime/model/glm47/mla_cpu.h"
#include "../../src/runtime/model/glm47/cpu_backend.h"
#include "../../src/runtime/model/glm47/q4k.h"
#include <chrono>
#include <cstring>
#include <iomanip>
#include <iostream>
#include <string>
#include <vector>
using namespace neurx::glm47;
int main(int argc,char**argv){try{
 if(argc!=2)return 2;
 GgufReader r(argv[1]);auto get=[&](std::string name)->const Tensor&{for(const auto&t:r.tensors())if(t.name==name)return t;throw std::runtime_error("missing "+name);};
 auto mat=[&](std::string name,size_t rows,size_t cols,size_t count){const auto&t=get(name);std::vector<uint64_t> d{cols,rows};if(count>1)d.push_back(count);if(t.dims!=d)throw std::runtime_error("shape "+name);return MatrixView{r.data(t),static_cast<size_t>(t.bytes),t.type,rows,cols,count};};
 auto norm=[&](std::string name,size_t n){const auto&t=get(name);if(t.type || t.dims!=std::vector<uint64_t>{n})throw std::runtime_error("norm shape");std::vector<float> v(n);auto p=r.data(t);for(size_t i=0;i<n;i++){uint32_t u=uint32_t(p[4*i])|(uint32_t(p[4*i+1])<<8)|(uint32_t(p[4*i+2])<<16)|(uint32_t(p[4*i+3])<<24);std::memcpy(&v[i],&u,4);}return v;};
 std::string p="blk.1.";auto qn=norm(p+"attn_q_a_norm.weight",768),kn=norm(p+"attn_kv_a_norm.weight",512),an=norm(p+"attn_norm.weight",2048);
 MlaWeights w{mat(p+"attn_q_a.weight",768,2048,1),qn.data(),qn.size(),mat(p+"attn_q_b.weight",5120,768,1),mat(p+"attn_kv_a_mqa.weight",576,2048,1),kn.data(),kn.size(),mat(p+"attn_k_b.weight",512,192,20),mat(p+"attn_v_b.weight",256,512,20),mat(p+"attn_output.weight",2048,5120,1)};
 if(r.uint_value("deepseek2.attention.head_count")!=20 || r.uint_value("deepseek2.rope.dimension_count")!=64 || r.uint_value("deepseek2.attention.q_lora_rank")!=768 || r.uint_value("deepseek2.attention.kv_lora_rank")!=512 || r.uint_value("deepseek2.context_length")!=202752 || r.float_value("deepseek2.rope.freq_base")!=1000000)throw std::runtime_error("metadata mismatch");
 MlaConfig c{2048,20,768,512,192,64,256,202752,1000000.,1e-6f,1.f/16.f};MlaCache cache(1,2,512,64);const auto& e=get("token_embd.weight");if(e.type!=12 || e.dims!=std::vector<uint64_t>{2048,154880})throw std::runtime_error("embed shape");
 auto dump=[](size_t pos,const char* name,const std::vector<float>& v){for(size_t i=0;i<v.size();i++)std::cout<<pos<<' '<<name<<' '<<i<<' '<<v[i]<<'\n';};std::cout<<std::setprecision(9);
 for(size_t pos=0;pos<2;pos++){std::vector<float>x(2048),in(2048),out(2048);auto row=r.data(e)+pos*8*144;for(size_t i=0;i<8;i++)decode_q4_k(row+i*144,x.data()+i*256);rms_norm(x.data(),an.data(),in.data(),2048,1e-5f);MlaTrace t;auto start=std::chrono::steady_clock::now();mla_step(c,w,1,in.data(),pos,cache,out.data(),&t);auto stop=std::chrono::steady_clock::now();std::cerr<<"position="<<pos<<" latency_ms="<<std::chrono::duration<double,std::milli>(stop-start).count()<<" kv_bytes="<<cache.allocated_bytes()<<'\n';dump(pos,"query",t.query);dump(pos,"latent",t.latent);dump(pos,"key",t.rotary_key);dump(pos,"scores",t.scores);dump(pos,"probs",t.probabilities);dump(pos,"output",t.output);}
 }catch(const std::exception&e){std::cerr<<e.what()<<'\n';return 1;}}
