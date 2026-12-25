#include "../../src/runtime/model/glm47/mla_cpu.h"
#include <algorithm>
#include <cmath>
#include <iostream>
#include <stdexcept>
using namespace neurx::glm47;
static MatrixView m(const float* p,size_t r,size_t c,size_t n=1){return {reinterpret_cast<const uint8_t*>(p),r*c*n*sizeof(float),0,r,c,n};}
static void near(float x,float y){if(std::abs(x-y)>2e-5f)throw std::runtime_error("numeric mismatch");}
int main(){try{
 float qaw[]={1,0,0,1},qn[]={1,1},qbw[]={1,0,0,0,0,0},kvaw[]={1,0,0,1,1,0,0,1},kn[]={1,1},kb[]={1,0},vb[]={1,0,0,1},ow[]={1,0,0,1};
 MlaConfig cfg{2,1,2,2,1,2,2,4,10000.f,0.f,1.f};
 MlaWeights w{m(qaw,2,2),qn,2,m(qbw,3,2),m(kvaw,4,2),kn,2,m(kb,2,1),m(vb,2,2),m(ow,2,2)};
 MlaCache a(7,4,2,2),b(7,4,2,2);float x1[]={1,0},x2[]={0,1},y[2]; MlaTrace tr;
 mla_step(cfg,w,7,x1,0,a,y,&tr); near(y[0],std::sqrt(2.f));near(y[1],0); if(a.size()!=1 || tr.scores.size()!=1) return 1;
 mla_step(cfg,w,7,x2,1,a,y,&tr);float s0=0, s1=0;float p=std::exp(s1)/(std::exp(s0)+std::exp(s1));near(tr.probabilities[1],p);near(y[0],std::sqrt(2.f)*(1-p));near(y[1],std::sqrt(2.f)*p);
 if(b.size()!=0) return 1;
 mla_step(cfg,w,7,x2,0,b,y,nullptr);if(b.size()!=1 || a.size()!=2) return 1;
 try{mla_step(cfg,w,7,x1,3,a,y,nullptr);return 1;}catch(const std::invalid_argument&){} if(a.size()!=2)return 1;
 try{mla_step(cfg,w,8,x1,2,a,y,nullptr);return 1;}catch(const std::invalid_argument&){} a.reset();if(a.size()!=0 || b.size()!=1)return 1;
 MlaCache shortcache(7,1,2,2);mla_step(cfg,w,7,x1,0,shortcache,y,nullptr);try{mla_step(cfg,w,7,x1,1,shortcache,y,nullptr);return 1;}catch(const std::invalid_argument&){} if(shortcache.size()!=1)return 1;
 float longrot[]={1,0};rope_interleaved(longrot,2,202751,1000000.);near(longrot[0],float(std::cos(202751.)));near(longrot[1],float(std::sin(202751.)));
 float z[]={1,2,3,4};rope_interleaved(z,4,1,10000.f);near(z[0],float(std::cos(1.)-2*std::sin(1.)));near(z[1],float(std::sin(1.)+2*std::cos(1.)));near(z[2],float(3*std::cos(.01)-4*std::sin(.01))); near(z[3],float(3*std::sin(.01)+4*std::cos(.01)));
 std::cout<<"PASS MLA causal scores, interleaved RoPE, positions and sequence isolation\n";
 }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}}
