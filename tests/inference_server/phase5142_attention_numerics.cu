#include "../../backend/platform/cuda/hybrid_attention_cuda.h"
#include <iomanip>
#include <iostream>
#include <vector>
using namespace neurx::cuda::hybrid;
static void dump(const std::vector<float>& v){for(float x:v) std::cout<<std::hexfloat<<x<<' '; std::cout<<'\n';}
int main(){
 AttentionConfig c{4,1,1,4,4,8,2,10000.,1e-5,true,1,1};
 AttentionWeights w{std::vector<float>(32,.1f),std::vector<float>(16,.2f),std::vector<float>(16,.3f),std::vector<float>(16,.4f),std::vector<float>(4,1.f),std::vector<float>(4,1.f)};
 FullAttentionSession s(c,w,1ULL<<20,0);
 Qwen35MropePositions p{{0},{1},{2}};
 auto first=s.forward({.1f,.2f,.3f,.4f},0,true,&p);
 auto next=s.forward({.3f,.1f,-.2f,.5f},1,true);
 for(const auto* t:{&first,&next}){dump(t->output);dump(t->q);dump(t->k);dump(t->v);dump(t->attention);}
}
