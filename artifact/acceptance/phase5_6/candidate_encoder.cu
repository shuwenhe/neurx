#include "backend/platform/cuda/qwen35_vision_encoder.h"
#include <fstream>
#include <iostream>
#include <vector>
void save(const std::string&p,const std::vector<float>&v){std::ofstream f(p,std::ios::binary);f.write(reinterpret_cast<const char*>(v.data()),v.size()*sizeof(float));if(!f)throw std::runtime_error("write failure");}
int main(int argc,char**argv){try{if(argc!=4)throw std::runtime_error("model pixels output_dir");std::vector<float>x(220*1536);std::ifstream f(argv[2],std::ios::binary);if(!f.read(reinterpret_cast<char*>(x.data()),x.size()*4))throw std::runtime_error("short input");neurx::cuda::hybrid::Qwen35VisionEncoder e(argv[1]);auto y=e.encode(x,10,22,[&](size_t i,const std::vector<float>&v){save(std::string(argv[3])+"/layer_"+std::to_string(i)+".f32",v);});save(std::string(argv[3])+"/merger.f32",y);std::cout<<"layers=27 merger="<<y.size()<<'\n';return 0;}catch(const std::exception&e){std::cerr<<e.what()<<'\n';return 1;}}
