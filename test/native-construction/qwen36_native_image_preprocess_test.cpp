#include "../../src/runtime/model/qwen35_native_image.h"
#include <cassert>
#include <cmath>
#include <iostream>
int main(int argc,char**argv){
 if(argc!=3)return 2;
 auto c=neurx::runtime::model::read_image_config(argv[1]);
 auto p=neurx::runtime::model::preprocess_image_file(argv[2],c);
 assert(p.grid_h==16 && p.grid_w==16 && p.patch_width==1536);
 assert(p.pixels.size()==size_t(256)*1536);
 for(size_t patch=0;patch<256;++patch)for(int c=0;c<3;++c)for(int i=0;i<512;++i){float v=p.pixels[patch*1536+c*512+i];assert(std::abs(v-(c==0?1.f:-1.f))<1e-6f);}
 std::cout<<"red image patch order and normalization passed\n";
}
