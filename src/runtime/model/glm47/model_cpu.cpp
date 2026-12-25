#include "model_cpu.h"
#include "cpu_backend.h"
#include "q4k.h"
#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstring>
#include <limits>
#include <map>
#include <stdexcept>
#include <utility>
namespace neurx::glm47 {
namespace {
constexpr size_t H=2048,HEADS=20,LAYERS=47,VOCAB=154880,QR=768,KR=512,NOPE=192,ROPE=64,VD=256,EXPERTS=64,MID=1536;
struct Layer {std::vector<float> an,qn,kn,fn,bias;LayerMlaWeights w{};};
void finite(const std::vector<float>& v,const char* where){for(float x:v)if(!std::isfinite(x))throw std::runtime_error(std::string("nonfinite ")+where);}
}
struct GlmCpuModel::Impl {
 GgufReader reader;std::map<std::string,const Tensor*> index;std::vector<ManifestEntry> manifest;std::vector<std::unique_ptr<Layer>> layers;const Tensor* embedding=nullptr;MatrixView output{};std::vector<float> final_norm;MlaConfig config{};
 explicit Impl(const std::string& path):reader(path){
  auto require=[&](const char* key,uint64_t expected){if(reader.uint_value(key)!=expected)throw std::runtime_error(std::string("unsupported metadata ")+key);};
  if(reader.string_value("general.architecture")!="deepseek2")throw std::runtime_error("unsupported architecture");
  for(const auto& item:reader.metadata()) if(item.first.rfind("deepseek2.rope.scaling",0)==0) throw std::runtime_error("unsupported rotary scaling metadata");
  require("deepseek2.block_count",LAYERS);require("deepseek2.embedding_length",H);require("deepseek2.feed_forward_length",10240);require("deepseek2.attention.head_count",HEADS);require("deepseek2.attention.head_count_kv",1);require("deepseek2.context_length",202752);require("deepseek2.vocab_size",VOCAB);require("deepseek2.attention.q_lora_rank",QR);require("deepseek2.attention.kv_lora_rank",KR);require("deepseek2.attention.key_length_mla",256);require("deepseek2.attention.value_length_mla",VD);require("deepseek2.attention.key_length",576);require("deepseek2.attention.value_length",512);require("deepseek2.rope.dimension_count",ROPE);require("deepseek2.expert_count",EXPERTS);require("deepseek2.expert_used_count",4);require("deepseek2.expert_shared_count",1);require("deepseek2.expert_feed_forward_length",MID);require("deepseek2.expert_group_count",1);require("deepseek2.expert_group_used_count",1);require("deepseek2.leading_dense_block_count",1);
  if(reader.float_value("deepseek2.rope.freq_base")!=1000000. || std::abs(reader.float_value("deepseek2.attention.layer_norm_rms_epsilon")-1e-5)>1e-10 || std::abs(reader.float_value("deepseek2.expert_weights_scale")-1.8)>1e-5 || !reader.bool_value("deepseek2.expert_weights_norm"))throw std::runtime_error("unsupported normalization/rotary/routing configuration");
  config={H,HEADS,QR,KR,NOPE,ROPE,VD,202752,1000000.,1e-6f,1.f/16.f};
  for(const auto& t:reader.tensors())if(!index.emplace(t.name,&t).second)throw std::runtime_error("duplicate tensor");
  embedding=&tensor("token_embd.weight",{H,VOCAB},"embedding",12);final_norm=norm("output_norm.weight",H,"final norm");output=matrix("output.weight",VOCAB,H,1,"output projection");
  layers.reserve(LAYERS);
  for(size_t i=0;i<LAYERS;i++){
   auto l=std::make_unique<Layer>();std::string p="blk."+std::to_string(i)+".";l->an=norm(p+"attn_norm.weight",H,"attention norm");l->qn=norm(p+"attn_q_a_norm.weight",QR,"query latent norm");l->kn=norm(p+"attn_kv_a_norm.weight",KR,"kv latent norm");l->fn=norm(p+"ffn_norm.weight",H,"feed-forward norm");
   MlaWeights a{matrix(p+"attn_q_a.weight",QR,H,1,"query latent projection"),l->qn.data(),QR,matrix(p+"attn_q_b.weight",HEADS*(NOPE+ROPE),QR,1,"query expansion"),matrix(p+"attn_kv_a_mqa.weight",KR+ROPE,H,1,"kv latent projection"),l->kn.data(),KR,matrix(p+"attn_k_b.weight",KR,NOPE,HEADS,"key projection"),matrix(p+"attn_v_b.weight",VD,KR,HEADS,"value projection"),matrix(p+"attn_output.weight",H,HEADS*VD,1,"attention output")};
   MatrixView g{},u{},d{};MoeWeights m{};
   if(i==0){g=matrix(p+"ffn_gate.weight",10240,H,1,"dense gate");u=matrix(p+"ffn_up.weight",10240,H,1,"dense up");d=matrix(p+"ffn_down.weight",H,10240,1,"dense down");}
   else {l->bias=norm(p+"exp_probs_b.bias",EXPERTS,"router selection bias");m={matrix(p+"ffn_gate_inp.weight",EXPERTS,H,1,"router"),l->bias.data(),EXPERTS,matrix(p+"ffn_gate_exps.weight",MID,H,EXPERTS,"expert gate"),matrix(p+"ffn_up_exps.weight",MID,H,EXPERTS,"expert up"),matrix(p+"ffn_down_exps.weight",H,MID,EXPERTS,"expert down"),matrix(p+"ffn_gate_shexp.weight",MID,H,1,"shared gate"),matrix(p+"ffn_up_shexp.weight",MID,H,1,"shared up"),matrix(p+"ffn_down_shexp.weight",H,MID,1,"shared down")};}
   l->w={l->an.data(),H,a,l->fn.data(),H,i!=0,g,u,d,m};layers.push_back(std::move(l));
  }
  if(manifest.size()!=844 || manifest.size()!=index.size())throw std::runtime_error("unrecognized or missing model tensors");
 }
 const Tensor& tensor(const std::string& name,std::vector<uint64_t> shape,const std::string& role,int type=-1){auto it=index.find(name);if(it==index.end())throw std::runtime_error("missing tensor "+name);auto& t=*it->second;if(t.dims!=shape || (type>=0 && t.type!=static_cast<uint32_t>(type)))throw std::runtime_error("invalid tensor "+name);manifest.push_back({name,role,std::move(shape),t.type});return t;}
 std::vector<float> norm(const std::string& name,size_t n,const std::string& role){const auto& t=tensor(name,{n},role,0);const uint8_t* p=reader.data(t);std::vector<float> v(n);for(size_t i=0;i<n;i++){uint32_t u=uint32_t(p[4*i])|(uint32_t(p[4*i+1])<<8)|(uint32_t(p[4*i+2])<<16)|(uint32_t(p[4*i+3])<<24);std::memcpy(&v[i],&u,4);}finite(v,"norm or bias");return v;}
 MatrixView matrix(const std::string& name,size_t rows,size_t cols,size_t count,const std::string& role){std::vector<uint64_t> shape{cols,rows};if(count>1)shape.push_back(count);const auto& t=tensor(name,std::move(shape),role);return {reader.data(t),static_cast<size_t>(t.bytes),t.type,rows,cols,count};}
};
struct GlmCpuSession::Impl {const GlmCpuModel& model;size_t pos=0;std::vector<std::unique_ptr<MlaCache>> cache;Impl(const GlmCpuModel& m,size_t n):model(m){cache.reserve(LAYERS);for(size_t i=0;i<LAYERS;i++)cache.push_back(std::make_unique<MlaCache>(i,n,KR,ROPE));}};
GlmCpuModel::GlmCpuModel(const std::string& path):impl_(std::make_unique<Impl>(path)){} GlmCpuModel::~GlmCpuModel()=default;
size_t GlmCpuModel::layer_count()const{return impl_->layers.size();}size_t GlmCpuModel::vocab_size()const{return VOCAB;}const std::vector<ManifestEntry>& GlmCpuModel::manifest()const{return impl_->manifest;}
std::unique_ptr<GlmCpuSession> GlmCpuModel::create_session(size_t n,size_t budget)const{constexpr size_t per=LAYERS*(KR+ROPE)*sizeof(float);if(!n || n>impl_->config.context || n>budget/per)throw std::invalid_argument("invalid context capacity or KV budget");return std::unique_ptr<GlmCpuSession>(new GlmCpuSession(*this,n));}
GlmCpuSession::GlmCpuSession(const GlmCpuModel& m,size_t n):impl_(std::make_unique<Impl>(m,n)){} GlmCpuSession::~GlmCpuSession()=default;
size_t GlmCpuSession::position()const{return impl_->pos;}size_t GlmCpuSession::kv_bytes()const{size_t total=0;for(const auto& x:impl_->cache)total+=x->allocated_bytes();return total;}void GlmCpuSession::reset(){for(auto& x:impl_->cache)x->reset();impl_->pos=0;}
std::vector<float> GlmCpuSession::forward(uint32_t token,ModelTrace* trace){
 auto& s=*impl_;auto& m=*s.model.impl_;if(token>=VOCAB || s.pos>=s.cache[0]->capacity())throw std::invalid_argument("token or context out of range");
 std::vector<float> x(H),next(H),hidden(H),logits(VOCAB);const uint8_t* row=m.reader.data(*m.embedding)+size_t(token)*(H/256)*144;for(size_t i=0;i<H/256;i++)decode_q4_k(row+i*144,x.data()+i*256);finite(x,"embedding");ModelTrace result;
 if(trace){result.layer_outputs.reserve(LAYERS);result.layer_ms.reserve(LAYERS);}
 try {
  for(size_t i=0;i<LAYERS;i++){auto start=std::chrono::steady_clock::now();layer_mla_step(m.config,m.layers[i]->w,i,x.data(),s.pos,*s.cache[i],4,1.8f,1e-5f,next.data(),nullptr);finite(next,"layer output");if(trace){result.layer_outputs.push_back(next);result.layer_ms.push_back(std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-start).count());}x.swap(next);}
  rms_norm(x.data(),m.final_norm.data(),hidden.data(),H,1e-5f);finite(hidden,"final hidden");auto start=std::chrono::steady_clock::now();quant_matvec(m.output.type,m.output.data,m.output.bytes,VOCAB,H,hidden.data(),logits.data());finite(logits,"logits");if(trace){result.final_hidden=hidden;result.logits_ms=std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-start).count();*trace=std::move(result);}s.pos++;return logits;
 } catch(...){for(auto& c:s.cache)if(c->size()>s.pos)c->rewind(s.pos);throw;}
}
}
