#include "backend/platform/cuda/qwen35_vision_position.h"
#include <fstream>
#include <iostream>
#include <vector>
int main(int argc,char**argv){if(argc!=6)return 2;try{int gh=std::stoi(argv[4]),gw=std::stoi(argv[5]);auto b=neurx::runtime::model::Qwen35VisionBinding::open(argv[1]);std::vector<float>x(size_t(gh)*gw*b.config().hidden_size);std::ifstream f(argv[2],std::ios::binary);if(!f.read(reinterpret_cast<char*>(x.data()),x.size()*sizeof(float)))return 3;auto y=neurx::cuda::hybrid::qwen35_vision_add_positions(b,x,gh,gw);std::ofstream o(argv[3],std::ios::binary);o.write(reinterpret_cast<const char*>(y.data()),y.size()*sizeof(float));return o?0:4;}catch(const std::exception&e){std::cerr<<e.what()<<'\n';return 1;}}
