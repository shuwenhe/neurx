#include "../../backend/platform/cuda/qwen35_vision_norm.h"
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
  if (s.dtype()!="BF16" || s.size()%2) throw std::runtime_error("invalid BF16 tensor");
  std::vector<uint16_t> raw(s.size()/2); s.copy(0,raw.data(),s.size());
  std::vector<float> result(raw.size());
  for(size_t i=0;i<raw.size();++i) {uint32_t bits=uint32_t(raw[i])<<16;std::memcpy(&result[i],&bits,4);}
  return result;
}
int main(int argc,char** argv) {
  if(argc!=2)return 2;
  auto model=neurx::runtime::model::Qwen35VisionBinding::open(argv[1]);
  auto w=read(model.tensor("patch_embed.proj.weight"));
  auto b=read(model.tensor("patch_embed.proj.bias"));
  const int hidden=int(model.config().hidden_size), width=int(w.size()/hidden);
  std::vector<float> patch(width);
  for(int i=0;i<width;++i)patch[i]=i%2? -0.5f:0.25f;
  auto input=neurx::cuda::hybrid::qwen35_vision_patch_embed(patch,w,b,width,hidden);
  double mean=0;for(float x:input)mean+=x;mean/=hidden;
  double variance=0;for(float x:input)variance+=(x-mean)*(x-mean);variance/=hidden;
  const double inverse=1/std::sqrt(variance+1e-6);
  double max_error=0;
  for(uint64_t layer=0;layer<model.config().depth;++layer) for(int norm=1;norm<=2;++norm) {
    auto prefix="blocks."+std::to_string(layer)+".norm"+std::to_string(norm)+".";
    auto gamma=read(model.tensor(prefix+"weight"));auto beta=read(model.tensor(prefix+"bias"));
    auto actual=neurx::cuda::hybrid::qwen35_vision_layer_norm(input,gamma,beta,hidden,1e-6f);
    for(int i=0;i<hidden;++i) {
      const double expected=(input[i]-mean)*inverse*gamma[i]+beta[i];
      const double error=std::abs(actual[i]-expected);max_error=std::max(max_error,error);
      if(error>0.015+0.005*std::abs(expected))
        throw std::runtime_error("layernorm CPU/GPU mismatch at "+prefix);
    }
  }
  std::cout<<"layers="<<model.config().depth<<" norms="<<2*model.config().depth
           <<" max_abs_error="<<max_error<<" reference=fp64_same_patch_input\n";
}
