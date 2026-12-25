#include "../../src/runtime/model/glm47/moe_cpu.h"
#include <cmath>
#include <cstring>
#include <iostream>
#include <stdexcept>
using namespace neurx::glm47;
static MatrixView view(const float* p,size_t rows,size_t cols,size_t experts=1) {return {reinterpret_cast<const uint8_t*>(p), rows*cols*experts*sizeof(float),0,rows,cols,experts};}
int main() {try {
 const float router[]={1,0,0,1},bias[]={0,0}, gate[]={1,0,0,1, 2,0,0,2},up[]={1,0,0,1, 1,0,0,1},down[]={1,0,0,1, 1,0,0,1};
 const float sg[]={1,0,0,1},su[]={1,0,0,1},sd[]={1,0,0,1};
 MoeWeights m{view(router,2,2),bias,2,view(gate,2,2,2),view(up,2,2,2),view(down,2,2,2),view(sg,2,2),view(su,2,2),view(sd,2,2)};
 float x[]={1,2},y[2]; MoeTrace trace; moe_forward(m,x,2,1,1.f,y,&trace);
 if(trace.selected.size()!=1 || trace.selected[0]!=1 || std::abs(trace.weights[0]-1.f)>1e-6f) throw std::runtime_error("routing");
 for(int i=0;i<2;i++) {float z=x[i];float expected=(2*z/(1+std::exp(-2*z)))*z + (z/(1+std::exp(-z)))*z; if(std::abs(y[i]-expected)>1e-5f)throw std::runtime_error("output");}
 m.expert_down.bytes--; try {moe_forward(m,x,2,1,1.f,y,nullptr); throw std::runtime_error("accepted truncated weights");}catch(const std::invalid_argument&) {}
 std::cout<<"PASS routed and shared expert execution, truncation rejection\n";
 } catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;} }
