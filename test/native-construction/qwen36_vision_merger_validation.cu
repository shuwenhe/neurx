#include "../../backend/platform/cuda/qwen35_vision_merger.h"
#include "../../backend/platform/cuda/qwen35_vision_patch.h"
#include "../../src/runtime/model/qwen35_vision_binding.h"
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <iostream>
#include <stdexcept>
#include <vector>
using neurx::runtime::model::TensorSlice;
std::vector<float> read(const TensorSlice& s){std::vector<uint16_t> a(s.size()/2);s.copy(0,a.data(),s.size());std::vector<float> o(a.size());for(size_t i=0;i<a.size();++i){uint32_t b=uint32_t(a[i])<<16;std::memcpy(&o[i],&b,4);}return o;}
float bf(float x){uint32_t b;std::memcpy(&b,&x,4);b+=0x7fff+((b>>16)&1);b&=0xffff0000u;std::memcpy(&x,&b,4);return x;}
std::vector<float> linear(const std::vector<float>& x,const std::vector<float>& w,const std::vector<float>& b,int rows,int in,int out){std::vector<float> y(size_t(rows)*out);for(int r=0;r<rows;++r)for(int o=0;o<out;++o){double sum=b[o];for(int i=0;i<in;++i)sum+=double(x[size_t(r)*in+i])*w[size_t(o)*in+i];y[size_t(r)*out+o]=bf(float(sum));}return y;}
int main(int argc,char** argv){if(argc!=2)return 2;auto model=neurx::runtime::model::Qwen35VisionBinding::open(argv[1]);int h=int(model.config().hidden_size),outdim=int(model.config().out_hidden_size),merged=h*4;auto get=[&](const std::string& s){return read(model.tensor("merger."+s));};auto pw=read(model.tensor("patch_embed.proj.weight")),pb=read(model.tensor("patch_embed.proj.bias"));int width=int(pw.size()/h);
 auto nw=get("norm.weight"),nb=get("norm.bias"),w1=get("linear_fc1.weight"),b1=get("linear_fc1.bias"),w2=get("linear_fc2.weight"),b2=get("linear_fc2.bias");
 for(int n:{4,8,16,64}){std::vector<float> x(size_t(n)*h);for(size_t i=0;i<x.size();++i)x[i]=bf(float(int((i*37+53)%257)-128)/128.f);auto actual=neurx::cuda::hybrid::qwen35_vision_merger(model,x);
  std::vector<float> normal(x.size());for(int r=0;r<n;++r){double mean=0;for(int i=0;i<h;++i)mean+=x[size_t(r)*h+i];mean/=h;double var=0;for(int i=0;i<h;++i){double d=x[size_t(r)*h+i]-mean;var+=d*d;}double inv=1/std::sqrt(var/h+1e-6);for(int i=0;i<h;++i)normal[size_t(r)*h+i]=bf(float((x[size_t(r)*h+i]-mean)*inv*nw[i]+nb[i]));}
  auto middle=linear(normal,w1,b1,n/4,merged,merged);for(float& v:middle){double d=v;v=bf(float(0.5*d*(1+std::erf(d/std::sqrt(2.0)))));}
  auto expected=linear(middle,w2,b2,n/4,merged,outdim);double maxerr=0,sq=0,ref2=0,aa=0,bb=0,dot=0,mae=0;size_t bad=0,worst=0;for(size_t i=0;i<actual.size();++i){double a=expected[i],b=actual[i];if(!std::isfinite(a)||!std::isfinite(b)){++bad;continue;}double e=std::abs(b-a);if(e>maxerr){maxerr=e;worst=i;}sq+=e*e;mae+=e;ref2+=a*a;aa+=a*a;bb+=b*b;dot+=a*b;}if(bad)throw std::runtime_error("merger nonfinite");std::cout<<"rmse="<<std::sqrt(sq/actual.size())<<" mae="<<mae/actual.size()<<" rel_l2="<<std::sqrt(sq/ref2)<<" cosine="<<dot/std::sqrt(aa*bb)<<" nonfinite="<<bad<<" worst="<<worst<<" ";
  std::cout<<"patches="<<n<<" output_tokens="<<n/4<<" output_hidden="<<outdim<<" max_abs_error="<<maxerr<<'\n';}
}
