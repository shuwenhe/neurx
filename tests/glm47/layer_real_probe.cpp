#include "../../src/runtime/model/glm47/gguf_reader.h"
#include "../../src/runtime/model/glm47/moe_cpu.h"
#include "../../src/runtime/model/glm47/layer_cpu.h"
#include "../../src/runtime/model/glm47/cpu_backend.h"
#include "../../src/runtime/model/glm47/q4k.h"
#include <cmath>
#include <cstring>
#include <iomanip>
#include <iostream>
#include <string>
#include <vector>
using namespace neurx::glm47;
int main(int argc,char** argv) {try {
 if(argc!=3) return 2;
 unsigned layer=std::stoul(argv[2]);
 if(layer==0 || layer>=47) return 2;
 GgufReader r(argv[1]); auto get=[&](const std::string& name)->const Tensor& {for(const auto& t:r.tensors()) if(t.name==name) return t; throw std::runtime_error("missing tensor "+name);};
 auto view=[&](const std::string& name,size_t rows,size_t cols,size_t n)->MatrixView {const auto& t=get(name); std::vector<uint64_t> expected{cols,rows}; if(n>1)expected.push_back(n); if(t.dims!=expected)throw std::runtime_error("shape mismatch "+name);return {r.data(t),static_cast<size_t>(t.bytes),t.type,rows,cols,n};};
 const std::string prefix="blk."+std::to_string(layer)+"."; const auto& bt=get(prefix+"exp_probs_b.bias"); if(bt.type!=0 || bt.dims!=std::vector<uint64_t>{64})throw std::runtime_error("bias shape");
 float bias[64];auto bp=r.data(bt); for(size_t i=0;i<64;i++) {uint32_t x=uint32_t(bp[4*i])|(uint32_t(bp[4*i+1])<<8)|(uint32_t(bp[4*i+2])<<16)|(uint32_t(bp[4*i+3])<<24);std::memcpy(&bias[i],&x,4);}
 MoeWeights w{view(prefix+"ffn_gate_inp.weight",64,2048,1),bias,64,view(prefix+"ffn_gate_exps.weight",1536,2048,64),view(prefix+"ffn_up_exps.weight",1536,2048,64),view(prefix+"ffn_down_exps.weight",2048,1536,64),view(prefix+"ffn_gate_shexp.weight",1536,2048,1),view(prefix+"ffn_up_shexp.weight",1536,2048,1),view(prefix+"ffn_down_shexp.weight",2048,1536,1)};
 const auto& emb=get("token_embd.weight"); if(emb.type!=12 || emb.dims!=std::vector<uint64_t>{2048,154880})throw std::runtime_error("embedding shape");
 std::vector<float> input(2048),out(2048); for(size_t i=0;i<8;i++)decode_q4_k(r.data(emb)+i*144,input.data()+i*256);
 auto load_norm=[&](const std::string& name,size_t n) {const auto& t=get(name);if(t.type!=0 || t.dims!=std::vector<uint64_t>{n})throw std::runtime_error("norm shape "+name);std::vector<float> z(n);auto p=r.data(t);for(size_t i=0;i<n;i++){uint32_t u=uint32_t(p[4*i])|(uint32_t(p[4*i+1])<<8)|(uint32_t(p[4*i+2])<<16)|(uint32_t(p[4*i+3])<<24);std::memcpy(&z[i],&u,4);}return z;};
 auto an=load_norm(prefix+"attn_norm.weight",2048), kn=load_norm(prefix+"attn_kv_a_norm.weight",512), fn=load_norm(prefix+"ffn_norm.weight",2048);
 const auto& vt=get(prefix+"attn_v_b.weight"); if(vt.dims!=std::vector<uint64_t>{512,256,20})throw std::runtime_error("value-b shape");
 MatrixView vb{r.data(vt),static_cast<size_t>(vt.bytes),vt.type,5120,512,1};
 SingleTokenLayerWeights lw{an.data(),an.size(),view(prefix+"attn_kv_a_mqa.weight",576,2048,1),kn.data(),kn.size(),vb,view(prefix+"attn_output.weight",2048,5120,1),fn.data(),fn.size(),w};
 SingleTokenTrace trace;layer_single_token(lw,input.data(),input.size(),4,1.8f,1e-5f,1e-6f,out.data(),&trace);
 std::cout<<std::setprecision(9)<<"layer "<<layer<<" down_types "<<w.expert_down.type<<' '<<w.shared_down.type<<"\n";
 for(size_t i=0;i<4;i++)std::cout<<"expert "<<trace.routing.selected[i]<<" weight "<<trace.routing.weights[i]<<'\n';
 auto dump=[&](const char* name,const std::vector<float>& v) {for(size_t i=0;i<v.size();i++){if(!std::isfinite(v[i]))throw std::runtime_error("nonfinite output");std::cout<<name<<' '<<i<<' '<<v[i]<<'\n';}};
 dump("normalized_input",trace.normalized_input);dump("kv",trace.kv);dump("attention",trace.attention);dump("residual",trace.attention_residual);dump("ffn",trace.normalized_ffn);dump("moe",trace.moe);dump("output",trace.output);
 }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;} }
