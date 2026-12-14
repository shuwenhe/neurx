#include "backend/platform/cuda/qwen35_model_session.h"
#include <algorithm>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <vector>
template<class T> std::vector<T> read(const char* name,size_t n){std::vector<T>x(n);std::ifstream f(name,std::ios::binary);if(!f.read(reinterpret_cast<char*>(x.data()),n*sizeof(T)))throw std::runtime_error("short input");return x;}
void save(const std::string& p,const std::vector<float>& x){std::ofstream f(p,std::ios::binary);f.write(reinterpret_cast<const char*>(x.data()),x.size()*sizeof(float));if(!f)throw std::runtime_error("write failure");}
int main(int argc,char**argv){try{if(argc!=5)throw std::runtime_error("MODEL IDS VISUAL PREFIX");auto ids=read<int32_t>(argv[2],79);auto v=read<float>(argv[3],55*2048);for(int mode=0;mode<2;++mode){const char* label=mode?"cache8":"default";std::cerr<<"begin="<<label<<'\n';neurx::cuda::hybrid::Qwen35ModelSession s(argv[1],2048,64,12ULL<<30,512ULL<<20,mode?2013265920ULL:0);auto slots=s.cache_layer_slots();std::cout<<label<<" layers="<<slots.size()<<" min_slots="<<*std::min_element(slots.begin(),slots.end())<<" max_slots="<<*std::max_element(slots.begin(),slots.end())<<'\n';auto y=s.prefill_images(ids,{{4,v,10,22}});save(std::string(argv[4])+"_"+label+"_0.f32",y);int forced[]={54018,220,19};for(int i=0;i<3;++i){y=s.decode(forced[i]);save(std::string(argv[4])+"_"+label+"_"+std::to_string(i+1)+".f32",y);}s.reset();y=s.prefill_images(ids,{{4,v,10,22}});save(std::string(argv[4])+"_"+label+"_reset.f32",y);std::cout<<label<<" reset_ok length="<<s.length()<<std::endl;}return 0;}catch(const std::exception&e){std::cerr<<e.what()<<'\n';return 1;}}
