#include "../../src/runtime/model/glm47/layer_mla.h"
#include <cmath>
#include <iostream>
#include <stdexcept>
using namespace neurx::glm47;
MatrixView m(const float* p,size_t r,size_t c,size_t n=1){return {reinterpret_cast<const uint8_t*>(p),r*c*n*sizeof(float),0,r,c,n};}
int main(){try{
 float eye[]={1,0,0,1},zero[]={0,0,0,0},norm[]={1,1},qbw[]={1,0,0,0,0,0},kvaw[]={1,0,0,1,1,0,0,1},kb[]={1,0},router[]={1,0},bias[]={0};
 MlaConfig c{2,1,2,2,1,2,2,4,10000.,0.f,1.f};MlaWeights a{m(eye,2,2),norm,2,m(qbw,3,2),m(kvaw,4,2),norm,2,m(kb,2,1),m(eye,2,2),m(eye,2,2)};
 MoeWeights moe{m(router,1,2),bias,1,m(zero,2,2),m(zero,2,2),m(zero,2,2),m(zero,2,2),m(zero,2,2),m(zero,2,2)};
 LayerMlaWeights w{norm,2,a,norm,2,false,m(zero,2,2),m(zero,2,2),m(zero,2,2),moe};MlaCache cache(1,4,2,2);float x[]={1,0},out[2];LayerMlaTrace t;
 layer_mla_step(c,w,1,x,0,cache,1,1.f,0.f,out,&t);if(cache.size()!=1 || std::abs(out[0]-(1+std::sqrt(2.f)))>1e-5 || std::abs(out[1])>1e-5)return 1;
 w.use_moe=true;layer_mla_step(c,w,1,x,1,cache,1,1.f,0.f,out,&t);if(cache.size()!=2)return 1;
 w.moe.expert_down.bytes=0;try{layer_mla_step(c,w,1,x,2,cache,1,1.f,0.f,out,nullptr);return 1;}catch(const std::invalid_argument&){}if(cache.size()!=2)throw std::runtime_error("failed layer advanced cache");
 std::cout<<"PASS dense and MoE layer sequencing with cache rollback\n";
 }catch(const std::exception&e){std::cerr<<e.what()<<'\n';return 1;}}
