#include "../../backend/platform/cuda/hybrid_attention_cuda.h"
#include "../../src/runtime/model/qwen35_checkpoint_binding.h"
#include "../../src/runtime/model/qwen35_weight_reader.h"
#include <cmath>
#include <cstdint>
#include <cstring>
#include <iostream>
#include <stdexcept>
using namespace neurx::cuda::hybrid;
using namespace neurx::runtime::model;
float bf(float x){uint32_t b;std::memcpy(&b,&x,4);b+=0x7fff+((b>>16)&1);b&=0xffff0000u;std::memcpy(&x,&b,4);return x;}
int main(int argc,char** argv){if(argc!=2)return 2;auto cp=Qwen35CheckpointBinding::open(argv[1]);auto c=cp.config();auto l=cp.layer(3);auto get=[&](const char* k){auto s=l.weights.at(k);return read_bf16_f32(s,s.size()*2);};auto input=read_bf16_f32(cp.embedding_row(10),c.hidden_size*4);
 AttentionConfig a{int(c.hidden_size),int(c.full.query_heads),int(c.full.kv_heads),int(c.full.head_dim),int(c.full.rotary_dim),4,1,c.full.theta,c.rms_epsilon,true,int(c.full.mrope_section[1]),int(c.full.mrope_section[2])};
 AttentionWeights w{get("self_attn.q_proj.weight"),get("self_attn.k_proj.weight"),get("self_attn.v_proj.weight"),get("self_attn.o_proj.weight"),get("self_attn.q_norm.weight"),get("self_attn.k_norm.weight")};
 FullAttentionSession s(a,w,3ULL<<30,256ULL<<20);auto base=s.forward(input,0,true);s.reset();Qwen35MropePositions p{{0},{1},{2}};auto actual=s.forward(input,0,true,&p);
 double maxerr=0;for(auto pair:std::vector<std::pair<const std::vector<float>*,const std::vector<float>*>>{{&base.q,&actual.q},{&base.k,&actual.k}}){int heads=int(pair.first->size())/a.head_dim;for(int head=0;head<heads;++head)for(int f=0;f<a.rotary_dim/2;++f){int position=f%3==1&&f<3*a.mrope_height_section?1:f%3==2&&f<3*a.mrope_width_section?2:0;float angle=position*std::pow(float(a.theta),-2.0f*f/a.rotary_dim),cs=bf(std::cos(angle)),sn=bf(std::sin(angle));size_t x=size_t(head)*a.head_dim+f,y=x+a.rotary_dim/2;float v=(*pair.first)[x],u=(*pair.first)[y];float ex=bf(bf(v*cs)-bf(u*sn)),ey=bf(bf(u*cs)+bf(v*sn));maxerr=std::max(maxerr,double(std::abs(ex-(*pair.second)[x])));maxerr=std::max(maxerr,double(std::abs(ey-(*pair.second)[y])));}}
 if(maxerr>0.02)throw std::runtime_error("real checkpoint mrope mismatch");std::cout<<"layer=3 max_abs_error="<<maxerr<<'\n';}
