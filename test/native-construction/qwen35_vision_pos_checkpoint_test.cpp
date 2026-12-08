#include "../../backend/platform/cuda/qwen35_vision_position.h"
#include "../../src/runtime/model/qwen35_vision_binding.h"
#include <cmath>
#include <cstdint>
#include <cstring>
#include <iostream>
#include <stdexcept>
#include <vector>
std::vector<float> read(const neurx::runtime::model::TensorSlice& s){std::vector<uint16_t> a(s.size()/2);s.copy(0,a.data(),s.size());std::vector<float> o(a.size());for(size_t i=0;i<a.size();++i){uint32_t b=uint32_t(a[i])<<16;std::memcpy(&o[i],&b,4);}return o;}
float bf(float x){uint32_t b;std::memcpy(&b,&x,4);b+=0x7fff+((b>>16)&1);b&=0xffff0000u;std::memcpy(&x,&b,4);return x;}
int main(int argc,char** argv){if(argc!=2)return 2;auto model=neurx::runtime::model::Qwen35VisionBinding::open(argv[1]);int h=int(model.config().hidden_size),side=int(std::sqrt(model.config().num_position_embeddings)),merge=int(model.config().spatial_merge_size);auto table=read(model.tensor("pos_embed.weight"));
 for(auto dims:{std::pair<int,int>{2,2},{4,4},{4,6}}){int gh=dims.first,gw=dims.second;std::vector<float> input(size_t(gh)*gw*h,0.25f);auto actual=neurx::cuda::hybrid::qwen35_vision_add_positions(model,input,gh,gw);double maxerr=0;
 for(int r=0;r<gh*gw;++r){int group=r/(merge*merge),local=r%(merge*merge),y=(group/(gw/merge))*merge+local/merge,x=(group%(gw/merge))*merge+local%merge;double fy=double(y)*(side-1)/(gh-1),fx=double(x)*(side-1)/(gw-1);int y0=int(fy),x0=int(fx),y1=std::min(y0+1,side-1),x1=std::min(x0+1,side-1);double dy=fy-y0,dx=fx-x0;
 for(int d=0;d<h;++d){auto at=[&](int a,int b){return table[(size_t(a)*side+b)*h+d];};double value=(1-dy)*((1-dx)*at(y0,x0)+dx*at(y0,x1))+dy*((1-dx)*at(y1,x0)+dx*at(y1,x1));float expect=bf(0.25f+bf(float(value)));double e=std::abs(actual[size_t(r)*h+d]-expect);maxerr=std::max(maxerr,e);if(e>0.02)throw std::runtime_error("position interpolation mismatch");}}
 std::cout<<"grid="<<gh<<"x"<<gw<<" max_abs_error="<<maxerr<<'\n';}
}
