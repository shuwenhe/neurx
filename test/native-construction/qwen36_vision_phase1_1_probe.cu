// Independent Layer 0 diagnostic. No GPU intermediate is fed into CPU reference.
#include "../../backend/platform/cuda/qwen35_vision_norm.h"
#include "../../backend/platform/cuda/qwen35_vision_patch.h"
#include "../../src/runtime/model/qwen35_vision_binding.h"
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <iomanip>
#include <iostream>
#include <limits>
#include <stdexcept>
#include <vector>
using Vec=std::vector<double>;
using FVec=std::vector<float>;
using neurx::runtime::model::TensorSlice;
FVec read_bf16(const TensorSlice& s){if(s.dtype()!="BF16"||s.size()%2)throw std::runtime_error("expected BF16");std::vector<uint16_t> raw(s.size()/2);s.copy(0,raw.data(),s.size());FVec out(raw.size());for(size_t i=0;i<out.size();++i){uint32_t b=uint32_t(raw[i])<<16;std::memcpy(&out[i],&b,4);}return out;}
float round_bf16(float v){uint32_t b;std::memcpy(&b,&v,4);if((b&0x7f800000u)==0x7f800000u)return v;b+=0x7fff+((b>>16)&1);b&=0xffff0000u;std::memcpy(&v,&b,4);return v;}
Vec norm_ref(const Vec& x,const FVec& gamma,const FVec& beta,size_t rows,size_t h,bool semantic){Vec y(x.size());for(size_t r=0;r<rows;++r){double sum=0;for(size_t i=0;i<h;++i)sum+=x[r*h+i];double mean=sum/h,var=0;for(size_t i=0;i<h;++i)var+=(x[r*h+i]-mean)*(x[r*h+i]-mean);var/=h;for(size_t i=0;i<h;++i){double v=(x[r*h+i]-mean)/std::sqrt(var+1e-6)*gamma[i]+beta[i];y[r*h+i]=semantic?round_bf16(float(v)):v;}}return y;}
Vec linear_ref(const Vec& x,const FVec& w,const FVec& b,size_t rows,size_t in,size_t out,bool semantic){Vec y(rows*out);for(size_t r=0;r<rows;++r)for(size_t j=0;j<out;++j){double s=0;for(size_t i=0;i<in;++i)s+=x[r*in+i]*w[j*in+i];s+=b[j];y[r*out+j]=semantic?round_bf16(float(s)):s;}return y;}
void metrics(const char* stage,const char* mode,const Vec& ref,const FVec& actual,size_t rows,size_t cols){if(ref.size()!=actual.size()||ref.size()!=rows*cols)throw std::runtime_error("shape");double ma=0,mr=0,ss=0,sa=0;size_t nan=0,inf=0,zero_ref=0;for(size_t i=0;i<ref.size();++i){if(std::isnan(ref[i])||std::isnan(actual[i])){++nan;continue;}if(!std::isfinite(ref[i])||!std::isfinite(actual[i])){++inf;continue;}double d=std::abs(double(actual[i])-ref[i]);ma=std::max(ma,d);if(ref[i]==0){++zero_ref;if(d!=0)mr=INFINITY;}else mr=std::max(mr,d/std::abs(ref[i]));sa+=d;ss+=d*d;}std::cout<<std::setprecision(10)<<"stage="<<stage<<" reference="<<mode<<" shape="<<rows<<"x"<<cols<<" max_abs="<<ma<<" max_rel="<<mr<<" rmse="<<std::sqrt(ss/ref.size())<<" mean_abs="<<sa/ref.size()<<" nan="<<nan<<" inf="<<inf<<" zero_ref="<<zero_ref<<"\n";if(nan||inf)throw std::runtime_error("nonfinite");}
int main(int argc,char** argv){if(argc!=2)return 2;auto model=neurx::runtime::model::Qwen35VisionBinding::open(argv[1]);auto c=model.config();const size_t h=c.hidden_size,n=4;if(h!=1152||c.num_heads!=16)throw std::runtime_error("unexpected checkpoint config");FVec input(n*h);for(size_t i=0;i<input.size();++i)input[i]=round_bf16(float(int((i*37+13)%257)-128)/128.0f);Vec x(input.begin(),input.end());auto g=read_bf16(model.tensor("blocks.0.norm1.weight")),b=read_bf16(model.tensor("blocks.0.norm1.bias"));auto nr=norm_ref(x,g,b,n,h,false),ns=norm_ref(x,g,b,n,h,true);auto ng=neurx::cuda::hybrid::qwen35_vision_layer_norm(input,g,b,int(h),1e-6f);metrics("norm1","fp64_math",nr,ng,n,h);metrics("norm1","bf16_round_fp64_accum",ns,ng,n,h);auto w=read_bf16(model.tensor("blocks.0.attn.qkv.weight")),qb=read_bf16(model.tensor("blocks.0.attn.qkv.bias"));auto qmath=linear_ref(nr,w,qb,n,h,3*h,false);auto qsem=linear_ref(ns,w,qb,n,h,3*h,true);auto qgpu=neurx::cuda::hybrid::qwen35_vision_patch_embed(ng,w,qb,int(h),int(3*h));metrics("qkv_chained","fp64_math",qmath,qgpu,n,3*h);metrics("qkv_chained","bf16_round_fp64_accum",qsem,qgpu,n,3*h);std::cout<<"diagnostic_only=1 thresholds=not_established timings=not_instrumented memory_peak=not_instrumented\n";}
