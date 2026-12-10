#include "/app/shuwen/neurx/backend/platform/cuda/qwen35_vision_block.h"
#include "/app/shuwen/neurx/backend/platform/cuda/qwen35_vision_observer.h"
#include <iostream>
#include <fstream>
#include <string>
using namespace neurx::cuda::hybrid;
int main(){try{std::vector<float>x(220*1152);std::ifstream f("/app/shuwen/neurx/artifact/acceptance/phase5_3_archive/phase52_assets/native_trace/layer_25.f32",std::ios::binary);if(!f.read((char*)x.data(),x.size()*4))return 2;auto m=neurx::runtime::model::Qwen35VisionBinding::open("/app/shuwen/model/Qwen3.6-35B-A3B");VisionObserver o;o.select=[](size_t l,const char*,const char*,size_t){return l==26;};o.capture=[](size_t,const char*op,const char*stage,const std::vector<float>&v,size_t r,size_t c){auto name=std::string("/tmp/neurx_phase53/native_")+op+"_"+stage+".f32";std::ofstream g(name,std::ios::binary);g.write((const char*)v.data(),v.size()*4);std::cout<<op<<"."<<stage<<" "<<r<<" "<<c<<"\n";};VisionObserverGuard guard(&o);auto out=qwen35_vision_block(m,26,x,10,22);std::ofstream g("/tmp/neurx_phase53/native_final.f32",std::ios::binary);g.write((const char*)out.data(),out.size()*4);return 0;}catch(const std::exception&e){std::cerr<<e.what()<<'\n';return 1;}}
