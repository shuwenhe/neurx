#include "../../src/runtime/model/glm47/cpu_backend.h"
#include <cmath>
#include <iostream>
#include <stdexcept>
using namespace neurx::glm47;
void near(float a,float b){if(std::abs(a-b)>1e-5) throw std::runtime_error("mismatch");}
int main(){ try {
 float q[]={1,0}, keys[]={1,0,0,1,1,1}, values[]={1,2,3,4,100,200}, out[2];
 causal_attention(q,keys,values,3,2,2,2,1.f,out); float a=std::exp(1.f)/(std::exp(1.f)+1); near(out[0],a+3*(1-a)); near(out[1],2*a+4*(1-a));
 float logits[]={0,1,2,3}, bias[]={10,0,0,0}, weights[2]; size_t ids[2]; route_experts(logits,bias,4,2,1.8f,ids,weights); if(ids[0]!=0 || ids[1]!=3) return 1; near(weights[0]+weights[1],1.8f); float p0=.5f,p3=1/(1+std::exp(-3.f)); near(weights[0],1.8f*p0/(p0+p3));
 std::cout<<"PASS causal attention mask and biased top-k routing\n";
 }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;} }
