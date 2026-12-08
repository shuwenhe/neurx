#include "../../backend/platform/cuda/qwen35_vision_attention.h"
#include "../../backend/platform/cuda/qwen35_vision_patch.h"
#include "../../src/runtime/model/qwen35_vision_binding.h"
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <iostream>
#include <stdexcept>
#include <string>
#include <vector>
using neurx::runtime::model::TensorSlice;
std::vector<float> read(const TensorSlice& s){std::vector<uint16_t> a(s.size()/2);s.copy(0,a.data(),s.size());std::vector<float> o(a.size());for(size_t i=0;i<a.size();++i){uint32_t b=uint32_t(a[i])<<16;std::memcpy(&o[i],&b,4);}return o;}
float bf(float x){uint32_t b;std::memcpy(&b,&x,4);b+=0x7fff+((b>>16)&1);b&=0xffff0000u;std::memcpy(&x,&b,4);return x;}
std::vector<float> linear(const std::vector<float>& x,const std::vector<float>& w,const std::vector<float>& b,int rows,int in,int out) {
 std::vector<float> y(size_t(rows)*out);for(int r=0;r<rows;++r)for(int o=0;o<out;++o){double sum=b[o];for(int i=0;i<in;++i)sum+=double(x[size_t(r)*in+i])*w[size_t(o)*in+i];y[size_t(r)*out+o]=bf(float(sum));}return y;
}
int main(int argc,char** argv){
 if(argc!=2)return 2;auto model=neurx::runtime::model::Qwen35VisionBinding::open(argv[1]);
 int h=int(model.config().hidden_size),heads=int(model.config().num_heads),dim=h/heads,n=4;
 auto pw=read(model.tensor("patch_embed.proj.weight")),pb=read(model.tensor("patch_embed.proj.bias"));int width=int(pw.size()/h);
 std::vector<float> pixels(size_t(width)*n);for(int r=0;r<n;++r)for(int i=0;i<width;++i)pixels[size_t(r)*width+i]=((i+r)%2)?-0.5f:0.25f;
 auto input=neurx::cuda::hybrid::qwen35_vision_patch_embed(pixels,pw,pb,width,h);
 double global=0;
 for(uint64_t layer=0;layer<model.config().depth;++layer){
  auto p="blocks."+std::to_string(layer)+".attn.";
  auto qweight=read(model.tensor(p+"qkv.weight")),qb=read(model.tensor(p+"qkv.bias"));
  auto oweight=read(model.tensor(p+"proj.weight")),ob=read(model.tensor(p+"proj.bias"));
  auto actual=neurx::cuda::hybrid::qwen35_vision_attention(input,qweight,qb,oweight,ob,2,2,2,heads,h);
  auto qkv=linear(input,qweight,qb,n,h,3*h);
  for(int row=0;row<n;++row)for(int q=0;q<2;++q)for(int head=0;head<heads;++head)for(int f=0;f<dim/2;++f){
   int coordinate=f<dim/4?row/2:row%2;int freq=f%(dim/4);
   double a=coordinate*std::pow(10000.0,-4.0*freq/dim),cs=std::cos(a),sn=std::sin(a);
   size_t base=size_t(row)*3*h+q*h+head*dim;float x=qkv[base+f],y=qkv[base+dim/2+f];
   qkv[base+f]=bf(float(x*cs-y*sn));qkv[base+dim/2+f]=bf(float(y*cs+x*sn));
  }
  std::vector<float> attention(size_t(n)*h);
  for(int row=0;row<n;++row)for(int head=0;head<heads;++head){double scores[4],mx=-1e300,den=0;
   for(int k=0;k<n;++k){double dot=0;for(int d=0;d<dim;++d)dot+=double(qkv[size_t(row)*3*h+head*dim+d])*qkv[size_t(k)*3*h+h+head*dim+d];
    scores[k]=bf(bf(float(dot))*float(1.0/std::sqrt(double(dim))));mx=std::max(mx,scores[k]);}
   for(double s:scores)den+=std::exp(s-mx);
   for(int d=0;d<dim;++d){double sum=0;for(int k=0;k<n;++k)sum+=double(bf(float(std::exp(scores[k]-mx)/den)))*qkv[size_t(k)*3*h+2*h+head*dim+d];attention[size_t(row)*h+head*dim+d]=bf(float(sum));}
  }
  auto expected=linear(attention,oweight,ob,n,h,h);double maxerr=0;
  for(size_t i=0;i<actual.size();++i){double err=std::abs(double(actual[i])-expected[i]);maxerr=std::max(maxerr,err);if(err>0.15+0.05*std::abs(expected[i]))throw std::runtime_error("attention mismatch layer "+std::to_string(layer));}
  global=std::max(global,maxerr);std::cout<<"layer="<<layer<<" max_abs_error="<<maxerr<<'\n';
 }
 std::cout<<"layers="<<model.config().depth<<" max_abs_error="<<global<<" reference=fp64_four_patches\n";
}
