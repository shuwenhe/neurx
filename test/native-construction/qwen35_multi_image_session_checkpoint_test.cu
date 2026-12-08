#include "../../backend/platform/cuda/qwen35_model_session.h"
#include "../../backend/platform/cuda/qwen35_vision_encoder.h"
#include <cmath>
#include <iostream>
#include <stdexcept>
#include <vector>
int main(int argc,char** argv){if(argc!=2)return 2;std::vector<float> first,second;{neurx::cuda::hybrid::Qwen35VisionEncoder e(argv[1]);auto c=e.config();int w=int(c.in_channels*c.temporal_patch_size*c.patch_size*c.patch_size);std::vector<float> p(size_t(4)*w,0.25f);first=e.encode(p,2,2);std::fill(p.begin(),p.end(),-0.5f);second=e.encode(p,2,2);}
 neurx::cuda::hybrid::Qwen35ModelSession s(argv[1],64,32,12ULL<<30,512ULL<<20);std::vector<int32_t> tokens{10,248056,20,248056,30};std::vector<neurx::cuda::hybrid::Qwen35ImageSpan> images{{1,first,2,2},{3,second,2,2}};auto out=s.prefill_images(tokens,images);if(s.length()!=5||out.size()!=s.config().vocab_size)throw std::runtime_error("multi-image prefill shape");for(float x:out)if(!std::isfinite(x))throw std::runtime_error("nonfinite logits");auto next=s.decode(31);if(s.length()!=6||next.size()!=out.size())throw std::runtime_error("multi-image decode");std::cout<<"images=2 image_tokens=2 prefill_tokens=5 decode_tokens=1\n";}
