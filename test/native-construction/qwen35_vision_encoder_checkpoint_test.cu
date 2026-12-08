#include "../../backend/platform/cuda/qwen35_vision_encoder.h"
#include <cmath>
#include <iostream>
#include <stdexcept>
#include <vector>
int main(int argc,char** argv){if(argc!=2)return 2;neurx::cuda::hybrid::Qwen35VisionEncoder model(argv[1]);auto c=model.config();int n=4,w=int(c.in_channels*c.temporal_patch_size*c.patch_size*c.patch_size);std::vector<float> pix(size_t(n)*w);for(size_t i=0;i<pix.size();++i)pix[i]=i%2?-0.5f:0.25f;size_t traced=0;auto out=model.encode(pix,2,2,[&](size_t i,const std::vector<float>& layer){if(i!=traced++||layer.size()!=size_t(n*c.hidden_size))throw std::runtime_error("bad layer trace");});if(traced!=c.depth||out.size()!=c.out_hidden_size)throw std::runtime_error("bad encoder dimensions");for(float x:out)if(!std::isfinite(x))throw std::runtime_error("bad embedding");std::cout<<"layers="<<traced<<" image_tokens="<<out.size()/c.out_hidden_size<<" hidden="<<c.out_hidden_size<<'\n';}
