#include "../../backend/platform/cuda/qwen35_vision_mlp.h"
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
std::vector<float> read(const TensorSlice& s) {
  std::vector<uint16_t> raw(s.size()/2);s.copy(0,raw.data(),s.size());
  std::vector<float> out(raw.size());for(size_t i=0;i<raw.size();++i){uint32_t bits=uint32_t(raw[i])<<16;std::memcpy(&out[i],&bits,4);}return out;
}
float bf16(float x) {
  uint32_t bits;std::memcpy(&bits,&x,4);bits+=0x7fff+((bits>>16)&1);bits&=0xffff0000u;std::memcpy(&x,&bits,4);return x;
}
int main(int argc,char** argv) {
  if(argc!=2)return 2;
  auto model=neurx::runtime::model::Qwen35VisionBinding::open(argv[1]);
  auto pw=read(model.tensor("patch_embed.proj.weight")),pb=read(model.tensor("patch_embed.proj.bias"));
  const int h=int(model.config().hidden_size),m=int(model.config().intermediate_size),width=int(pw.size()/h);
  std::vector<float> patch(width);for(int i=0;i<width;++i)patch[i]=i%2?-0.5f:0.25f;
  auto x=neurx::cuda::hybrid::qwen35_vision_patch_embed(patch,pw,pb,width,h);
  double global=0;
  for(uint64_t layer=0;layer<model.config().depth;++layer) {
    auto pre="blocks."+std::to_string(layer)+".mlp.";
    auto w1=read(model.tensor(pre+"linear_fc1.weight")),b1=read(model.tensor(pre+"linear_fc1.bias"));
    auto w2=read(model.tensor(pre+"linear_fc2.weight")),b2=read(model.tensor(pre+"linear_fc2.bias"));
    auto actual=neurx::cuda::hybrid::qwen35_vision_mlp(x,w1,b1,w2,b2,h,m);
    std::vector<float> hidden(m);
    for(int i=0;i<m;++i) {double sum=b1[i];for(int j=0;j<h;++j)sum+=double(w1[size_t(i)*h+j])*x[j];
      double a=bf16(float(sum)); hidden[i]=bf16(float(0.5*a*(1+std::tanh(std::sqrt(2.0/3.14159265358979323846)*(a+0.044715*a*a*a)))));}
    double maxerr=0;
    for(int i=0;i<h;++i){double sum=b2[i];for(int j=0;j<m;++j)sum+=double(w2[size_t(i)*m+j])*hidden[j];
      double expected=bf16(float(sum));double e=std::abs(expected-actual[i]);maxerr=std::max(maxerr,e);
      if(e>0.05+0.04*std::abs(expected))throw std::runtime_error("MLP mismatch at layer "+std::to_string(layer));}
    global=std::max(global,maxerr);std::cout<<"layer="<<layer<<" max_abs_error="<<maxerr<<'\n';
  }
  std::cout<<"layers="<<model.config().depth<<" max_abs_error="<<global<<" reference=fp64_same_patch_input\n";
}
