#include "backend/platform/cuda/qwen35_vision_block.h"
#include "src/runtime/model/qwen35_vision_binding.h"
#include <fstream>
#include <iostream>
#include <vector>
#include <string>
#include <stdexcept>
int main(int argc,char**argv){try{if(argc!=4)throw std::runtime_error("MODEL OFFICIAL_INPUT_DIR OUTPUT_DIR");auto m=neurx::runtime::model::Qwen35VisionBinding::open(argv[1]);for(int i=0;i<27;i++){char name[64];std::snprintf(name,sizeof(name),"input_%02d.f32",i);std::ifstream in(std::string(argv[2])+"/"+name,std::ios::binary);std::vector<float>x(220*1152);if(!in.read(reinterpret_cast<char*>(x.data()),x.size()*sizeof(float)))throw std::runtime_error(name);auto y=neurx::cuda::hybrid::qwen35_vision_block(m,i,x,10,22);std::snprintf(name,sizeof(name),"output_%02d.f32",i);std::ofstream out(std::string(argv[3])+"/"+name,std::ios::binary);out.write(reinterpret_cast<const char*>(y.data()),y.size()*sizeof(float));if(!out)throw std::runtime_error(name);std::cout<<i<<std::endl;}return 0;}catch(const std::exception&e){std::cerr<<e.what()<<std::endl;return 1;}}
