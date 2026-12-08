#include "../../backend/platform/cuda/qwen35_model_session.h"
#include "../../backend/platform/cuda/qwen35_vision_encoder.h"
#include <cmath>
#include <iostream>
#include <stdexcept>
#include <vector>
int main(int argc,char** argv){if(argc!=2)return 2;std::vector<float> visual;{neurx::cuda::hybrid::Qwen35VisionEncoder encoder(argv[1]);auto c=encoder.config();int width=int(c.in_channels*c.temporal_patch_size*c.patch_size*c.patch_size);std::vector<float> pix(size_t(4)*width);for(size_t i=0;i<pix.size();++i)pix[i]=i%2?-0.5f:0.25f;visual=encoder.encode(pix,2,2);}
 neurx::cuda::hybrid::Qwen35ModelSession s(argv[1],64,32,12ULL<<30,512ULL<<20);std::vector<int32_t> tokens{10,248056,20};auto plain=s.prefill(tokens);s.reset();auto image=s.prefill_image(tokens,1,visual,2,2);if(image.size()!=plain.size()||s.length()!=3)throw std::runtime_error("image prefill shape/length");double maxdiff=0;for(size_t i=0;i<image.size();++i){if(!std::isfinite(image[i]))throw std::runtime_error("nonfinite logits");maxdiff=std::max(maxdiff,double(std::abs(image[i]-plain[i])));}if(maxdiff==0)throw std::runtime_error("image embeddings did not affect logits");auto next=s.decode(21);if(s.length()!=4||next.size()!=image.size())throw std::runtime_error("image decode failed");std::cout<<"vision_tokens=1 prefill_tokens=3 decode_tokens=1 max_logit_difference="<<maxdiff<<'\n';}
