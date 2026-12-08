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
 for(int n:{4,8}){std::vector<float> pix(size_t(n)*width);for(int r=0;r<n;++r)for(int j=0;j<width;++j)pix[size_t(r)*width+j]=((j+r)%2)?float(r-4)/8.0f:float(r+1)/16.0f;auto x=neurx::cuda::hybrid::qwen35_vision_patch_embed(pix,pw,pb,width,h);auto actual=neurx::cuda::hybrid::qwen35_vision_merger(model,x);
  std::vector<float> normal(x.size());for(int r=0;r<n;++r){double mean=0;for(int i=0;i<h;++i)mean+=x[size_t(r)*h+i];mean/=h;double var=0;for(int i=0;i<h;++i){double d=x[size_t(r)*h+i]-mean;var+=d*d;}double inv=1/std::sqrt(var/h+1e-6);for(int i=0;i<h;++i)normal[size_t(r)*h+i]=bf(float((x[size_t(r)*h+i]-mean)*inv*nw[i]+nb[i]));}
  auto middle=linear(normal,w1,b1,n/4,merged,merged);for(float& v:middle){double d=v;v=bf(float(0.5*d*(1+std::erf(d/std::sqrt(2.0)))));}
  auto expected=linear(middle,w2,b2,n/4,merged,outdim);double maxerr=0;for(size_t i=0;i<actual.size();++i){double e=std::abs(actual[i]-expected[i]);maxerr=std::max(maxerr,e);if(e>0.15+0.05*std::abs(expected[i]))throw std::runtime_error("vision merger CPU/GPU mismatch");}
  std::cout<<"patches="<<n<<" output_tokens="<<n/4<<" output_hidden="<<outdim<<" max_abs_error="<<maxerr<<'\n';}
}
