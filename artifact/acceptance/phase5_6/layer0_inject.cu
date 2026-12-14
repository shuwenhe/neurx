#include "backend/platform/cuda/qwen35_vision_block.h"
#include "src/runtime/model/qwen35_vision_binding.h"
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <vector>
int main(int argc,char** argv){try{if(argc!=4)throw std::runtime_error("MODEL INPUT.f32 OUTPUT.f32 required");std::vector<float> x(220*1152);std::ifstream f(argv[2],std::ios::binary);if(!f.read(reinterpret_cast<char*>(x.data()),x.size()*sizeof(float)))throw std::runtime_error("short input"); auto b=neurx::runtime::model::Qwen35VisionBinding::open(argv[1]);auto y=neurx::cuda::hybrid::qwen35_vision_block(b,0,x,10,22);std::ofstream o(argv[3],std::ios::binary);o.write(reinterpret_cast<const char*>(y.data()),y.size()*sizeof(float));if(!o)throw std::runtime_error("write failed");std::cout<<"layer=0 elements="<<y.size()<<'\n';return 0;}catch(const std::exception&e){std::cerr<<e.what()<<'\n';return 1;}}
