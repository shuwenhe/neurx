#include "backend/platform/cuda/qwen35_vision_position.h"
#include <fstream>
#include <iostream>
#include <vector>
int main(int argc,char**argv){if(argc!=4)return 2;std::vector<float>x(220*1152);std::ifstream f(argv[2],std::ios::binary);if(!f.read(reinterpret_cast<char*>(x.data()),x.size()*4))return 3;try{auto b=neurx::runtime::model::Qwen35VisionBinding::open(argv[1]);auto y=neurx::cuda::hybrid::qwen35_vision_add_positions(b,x,10,22);std::ofstream o(argv[3],std::ios::binary);o.write(reinterpret_cast<char*>(y.data()),y.size()*4);return o?0:4;}catch(const std::exception&e){std::cerr<<e.what()<<'\n';return 1;}}
