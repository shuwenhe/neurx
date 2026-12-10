#include "/app/shuwen/neurx/backend/platform/cuda/qwen35_vision_encoder.h"
#include "/app/shuwen/neurx/backend/platform/cuda/qwen35_vision_patch.h"
#include <vector>
#include <fstream>
#include <iostream>
#include <cstring>
#include <cstdio>
using namespace neurx::cuda::hybrid;
std::vector<float> readbf(const neurx::runtime::model::TensorSlice& t){std::vector<unsigned short>b(t.size()/2);t.copy(0,b.data(),t.size());std::vector<float> v(b.size());for(size_t i=0;i<b.size();++i){unsigned int x=unsigned(b[i])<<16;std::memcpy(&v[i],&x,4);}return v;}
void write(const std::string& p,const std::vector<float>& v){std::ofstream f(p,std::ios::binary);f.write(reinterpret_cast<const char*>(v.data()),v.size()*sizeof(float));if(!f)throw std::runtime_error("write failed");}
int main(){try{const char* model="/app/shuwen/model/Qwen3.6-35B-A3B";const std::string dir="/tmp/neurx_phase52_assets/native_trace/";std::vector<float> pix(220*1536);std::ifstream f("/tmp/neurx_phase52_assets/official_pixels.f32",std::ios::binary);if(!f.read(reinterpret_cast<char*>(pix.data()),pix.size()*sizeof(float)))return 2;auto binding=neurx::runtime::model::Qwen35VisionBinding::open(model);auto patch=qwen35_vision_patch_embed(pix,readbf(binding.tensor("patch_embed.proj.weight")),readbf(binding.tensor("patch_embed.proj.bias")),1536,1152);write(dir+"patch_embed.f32",patch);Qwen35VisionEncoder enc(model);auto y=enc.encode(pix,10,22,[&](size_t i,const std::vector<float>& x){char name[64];std::snprintf(name,sizeof(name),"layer_%02zu.f32",i);write(dir+name,x);});write(dir+"merger.f32",y);std::cout<<"layers=27 merger="<<y.size()<<"\n";return 0;}catch(const std::exception&e){std::cerr<<e.what()<<'\n';return 1;}}
