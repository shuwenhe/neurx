#include "../../../../src/runtime/model/qwen35_native_image.h"
#include <fstream>
#include <iostream>
using namespace neurx::runtime::model;
int main(int argc,char** argv){try{if(argc!=4)return 2;auto c=read_image_config(argv[1]);c.max_pixels=65536;auto p=preprocess_image_file(argv[2],c,[&](int ow,int oh,int w,int h,const std::vector<float>& rgb){std::ofstream f(argv[3],std::ios::binary);f.write(reinterpret_cast<const char*>(rgb.data()),rgb.size()*sizeof(float));std::cout<<ow<<' '<<oh<<' '<<w<<' '<<h<<'\n';});return 0;}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}}
