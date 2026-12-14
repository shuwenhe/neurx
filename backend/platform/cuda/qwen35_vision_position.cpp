#include "qwen35_vision_position.h"
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <stdexcept>
namespace neurx::cuda::hybrid {
namespace {
float bf(float x){if(!std::isfinite(x))throw std::runtime_error("nonfinite visual position value");uint32_t b;std::memcpy(&b,&x,4);b+=0x7fff+((b>>16)&1);b&=0xffff0000u;std::memcpy(&x,&b,4);return x;}
}
std::vector<float> qwen35_vision_add_positions(const neurx::runtime::model::Qwen35VisionBinding& model,const std::vector<float>& input,int gh,int gw){
 const auto& c=model.config();int merge=int(c.spatial_merge_size),h=int(c.hidden_size),side=int(std::sqrt(double(c.num_position_embeddings)));
 if(gh<=0||gw<=0||merge<=0||gh%merge||gw%merge||int64_t(gh)*gw>1048576||input.size()!=uint64_t(gh)*gw*h)throw std::invalid_argument("invalid visual position grid");
 auto slice=model.tensor("pos_embed.weight");std::vector<uint16_t> raw(slice.size()/2);slice.copy(0,raw.data(),slice.size());
 auto at=[&](int row,int col,int d){uint32_t bits=uint32_t(raw[(size_t(row)*side+col)*h+d])<<16;float result;std::memcpy(&result,&bits,4);return result;};
 std::vector<float> out(input.size());
 for(int row=0;row<gh*gw;++row){int group=row/(merge*merge),local=row%(merge*merge),y=(group/(gw/merge))*merge+local/merge,x=(group%(gw/merge))*merge+local%merge;
  float fy=gh==1?0.0f:float(y)*float(side-1)/float(gh-1),fx=gw==1?0.0f:float(x)*float(side-1)/float(gw-1);
  int y0=int(fy),x0=int(fx),y1=std::min(y0+1,side-1),x1=std::min(x0+1,side-1);float dy=fy-y0,dx=fx-x0;
  // The official BF16 path rounds interpolation weights, products and each
  // addition separately before adding the position to the patch embedding.
  for(int d=0;d<h;++d){
   float p0=bf(bf((1-dy)*(1-dx))*at(y0,x0,d));
   float p1=bf(bf((1-dy)*dx)*at(y0,x1,d));
   float p2=bf(bf(dy*(1-dx))*at(y1,x0,d));
   float p3=bf(bf(dy*dx)*at(y1,x1,d));
   float pos=bf(bf(bf(p0+p1)+p2)+p3);
   out[size_t(row)*h+d]=bf(input[size_t(row)*h+d]+pos);
  }
 }
 return out;
}
}
