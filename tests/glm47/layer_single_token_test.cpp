#include "../../src/runtime/model/glm47/layer_cpu.h"
#include <cmath>
#include <iostream>
#include <stdexcept>
using namespace neurx::glm47;
static MatrixView v(const float* p,size_t r,size_t c,size_t e=1){return {reinterpret_cast<const uint8_t*>(p),r*c*e*sizeof(float),0,r,c,e};}
int main(){try {
 const float norm[]={1,1}, kvnorm[]={1,1}, kv[]={1,0,0,1,0,0}, eye[]={1,0,0,1}, router[]={1,0}, bias[]={0}, zeros[]={0,0,0,0};
 MoeWeights moe{v(router,1,2),bias,1,v(zeros,2,2),v(zeros,2,2),v(zeros,2,2),v(zeros,2,2),v(zeros,2,2),v(zeros,2,2)};
 SingleTokenLayerWeights w{norm,2,v(kv,3,2),kvnorm,2,v(eye,2,2),v(eye,2,2),norm,2,moe};
 float input[]={1,2},out[2]; SingleTokenTrace trace; layer_single_token(w,input,2,1,1.f,0.f,0.f,out,&trace);
 float scale=1/std::sqrt(2.5f); for(int i=0;i<2;i++){float expected=input[i]+input[i]*scale;if(std::abs(out[i]-expected)>1e-5) throw std::runtime_error("residual mismatch");}
 if(trace.attention.size()!=2 || trace.output.size()!=2) return 1;
 std::cout<<"PASS one-token attention/residual/MoE composition\n";
 }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}}
