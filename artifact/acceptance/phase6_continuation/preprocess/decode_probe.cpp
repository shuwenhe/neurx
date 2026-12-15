#include "../../../../src/runtime/model/qwen35_native_image.cpp"
#include <iostream>
int main(int argc,char** argv){try{if(argc!=3)return 2;auto p=neurx::runtime::model::load(argv[1]);std::ofstream f(argv[2],std::ios::binary);f.write(reinterpret_cast<const char*>(p.rgb.data()),p.rgb.size()*sizeof(float));std::cout<<p.w<<' '<<p.h<<'\n';return f?0:1;}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}}
