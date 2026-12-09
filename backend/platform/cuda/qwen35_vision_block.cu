#include "qwen35_vision_block.h"
#include "qwen35_vision_observer.h"
#include "qwen35_vision_attention.h"
#include "qwen35_vision_mlp.h"
#include "qwen35_vision_norm.h"
#include <cmath>
#include <cstdint>
#include <cstring>
#include <limits>
#include <stdexcept>
#include <string>
namespace neurx::cuda::hybrid {
namespace {
std::vector<float> read(const neurx::runtime::model::TensorSlice& slice){
 if(slice.dtype()!="BF16"||slice.size()%2)throw std::runtime_error("invalid vision BF16 tensor");
 std::vector<uint16_t> raw(slice.size()/2);slice.copy(0,raw.data(),slice.size());std::vector<float> out(raw.size());
 for(size_t i=0;i<raw.size();++i){uint32_t bits=uint32_t(raw[i])<<16;std::memcpy(&out[i],&bits,4);}return out;
}
float bf(float x){if(!std::isfinite(x))throw std::runtime_error("nonfinite vision residual");uint32_t b;std::memcpy(&b,&x,4);b+=0x7fff+((b>>16)&1);b&=0xffff0000u;std::memcpy(&x,&b,4);return x;}
}
std::vector<float> qwen35_vision_block(const neurx::runtime::model::Qwen35VisionBinding& model,
    size_t layer,const std::vector<float>& input,int gh,int gw){
 const auto& c=model.config();if(layer>=c.depth||c.hidden_size>INT32_MAX||c.intermediate_size>INT32_MAX||
     c.num_heads>INT32_MAX||c.spatial_merge_size>INT32_MAX)throw std::invalid_argument("invalid vision layer or dimension");
 const int h=int(c.hidden_size),m=int(c.intermediate_size);auto prefix="blocks."+std::to_string(layer)+".";
 auto get=[&](const std::string& name){return read(model.tensor(prefix+name));};
 VisionObserverScope layer_scope(layer, "");
 std::vector<float> normalized; { VisionObserverScope scope(layer,"norm1"); normalized=qwen35_vision_layer_norm(input,get("norm1.weight"),get("norm1.bias"),h,1e-6f); }
 auto mixed=qwen35_vision_attention(normalized,get("attn.qkv.weight"),get("attn.qkv.bias"),
     get("attn.proj.weight"),get("attn.proj.bias"),gh,gw,int(c.spatial_merge_size),int(c.num_heads),h);
 for(size_t i=0;i<mixed.size();++i)mixed[i]=bf(mixed[i]+input[i]);
 { VisionObserverScope scope(layer,"norm2"); normalized=qwen35_vision_layer_norm(mixed,get("norm2.weight"),get("norm2.bias"),h,1e-6f); }
 auto out=qwen35_vision_mlp(normalized,get("mlp.linear_fc1.weight"),get("mlp.linear_fc1.bias"),
     get("mlp.linear_fc2.weight"),get("mlp.linear_fc2.bias"),h,m);
 for(size_t i=0;i<out.size();++i)out[i]=bf(out[i]+mixed[i]);return out;
}
}
