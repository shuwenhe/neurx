#include "backend/platform/cuda/qwen35_model_session.h"
#include <fstream>
#include <iostream>
#include <vector>
#include <stdexcept>
template<class T> std::vector<T> read(const char* name,size_t n){std::vector<T> x(n);std::ifstream f(name,std::ios::binary);if(!f.read(reinterpret_cast<char*>(x.data()),n*sizeof(T)))throw std::runtime_error("short input");return x;}
int main(int argc,char**argv){try{if(argc!=6)throw std::runtime_error("MODEL IDS VISUAL1 VISUAL2 PREFIX");auto ids=read<int32_t>(argv[2],79);auto v1=read<float>(argv[3],55*2048);auto v2=read<float>(argv[4],55*2048);neurx::cuda::hybrid::Qwen35ModelSession s(argv[1],2048,64,12ULL<<30,512ULL<<20);for(int i=0;i<2;++i){if(i)s.reset();auto y=s.prefill_images(ids,{{4,i?v2:v1,10,22}});std::string name=std::string(argv[5])+(i?"_official_visual.f32":"_native_visual.f32");std::ofstream f(name,std::ios::binary);f.write(reinterpret_cast<const char*>(y.data()),y.size()*sizeof(float));if(!f)throw std::runtime_error("write failure");std::cout<<name<<" elements="<<y.size()<<'\n';}return 0;}catch(const std::exception&e){std::cerr<<e.what()<<'\n';return 1;}}
