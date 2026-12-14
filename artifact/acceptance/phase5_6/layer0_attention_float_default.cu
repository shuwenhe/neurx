#include "backend/platform/cuda/qwen35_vision_block.h"
#include "src/runtime/model/qwen35_vision_binding.h"
#include "backend/platform/cuda/qwen35_vision_observer.h"
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <vector>
int main(int argc,char** argv){try{if(argc!=4)throw std::runtime_error("MODEL INPUT.f32 OUTPUT.f32 required");std::vector<float> x(220*1152);std::ifstream f(argv[2],std::ios::binary);if(!f.read(reinterpret_cast<char*>(x.data()),x.size()*sizeof(float)))throw std::runtime_error("short input"); auto b=neurx::runtime::model::Qwen35VisionBinding::open(argv[1]);neurx::cuda::hybrid::VisionObserver ob;
ob.select=[](size_t,const char* op,const char* stage,size_t){return (std::string(stage)=="rope_output" || std::string(stage)=="av_output") || (std::string(stage)=="output" && (std::string(op)=="norm1" || std::string(op)=="norm2" || std::string(op)=="qkv" || std::string(op)=="projection" || std::string(op)=="fc1" || std::string(op)=="fc2"));};
ob.capture=[](size_t,const char* op,const char* stage,const std::vector<float>& v,size_t,size_t){std::ofstream f(std::string("artifact/acceptance/phase5_6/native_attention_float_default/")+(std::string(op)=="attention" ? stage : op)+".f32",std::ios::binary);f.write(reinterpret_cast<const char*>(v.data()),v.size()*sizeof(float));if(!f)throw std::runtime_error("observer write");};
neurx::cuda::hybrid::VisionObserverGuard guard(&ob);auto y=neurx::cuda::hybrid::qwen35_vision_block(b,0,x,10,22);std::ofstream o(argv[3],std::ios::binary);o.write(reinterpret_cast<const char*>(y.data()),y.size()*sizeof(float));if(!o)throw std::runtime_error("write failed");std::cout<<"layer=0 elements="<<y.size()<<'\n';return 0;}catch(const std::exception&e){std::cerr<<e.what()<<'\n';return 1;}}
