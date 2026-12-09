#include "../../src/runtime/model/qwen35_native_image.h"
#include <fstream>
#include <iostream>
int main(int argc,char**argv){try{if(argc<4||argc>5)return 2;auto c=neurx::runtime::model::read_image_config(argv[1]);if(argc==5)c.max_pixels=std::stoi(argv[4]);auto p=neurx::runtime::model::preprocess_image_file(argv[2],c);std::ofstream f(argv[3],std::ios::binary);f.write(reinterpret_cast<const char*>(p.pixels.data()),p.pixels.size()*sizeof(float));if(!f)return 1;std::cout<<p.width<<" "<<p.height<<" "<<p.grid_h<<" "<<p.grid_w<<" "<<p.patch_width<<"\n";return 0;}catch(const std::exception&e){std::cerr<<e.what()<<"\n";return 1;}}
