#include "qwen35_native_reference.h"
#include <cmath>
#include <cstdint>
#include <iostream>
#include <stdexcept>
using namespace neurx::reference;
static void require(bool ok,const char* msg) { if(!ok) throw std::runtime_error(msg); }
int main() {
 try {
  require(float_to_bf16(1.0f)==0x3f80 && bf16_to_float(0xbf80)==-1.0f,"BF16 conversion");
  require(float_to_bf16(1.00390625f)==0x3f80 && float_to_bf16(1.01171875f)==0x3f82,"ties to even");
  auto dot=matvec({1,2,3,4},{2,3},2,2);
  require(dot==std::vector<double>({8,18}),"FP64 matvec");
  auto p=softmax({1000,1000,999});auto ids=top_k(p,2);
  require(ids==std::vector<size_t>({0,1}) && std::abs(p[0]+p[1]+p[2]-1)<1e-14,"softmax topk");
  MoeInput in;in.hidden=1;in.experts=2;in.top_k=2;in.intermediate=1;in.shared_intermediate=1;
  in.input={1};in.router={0,0};in.shared_gate={0};in.shared_gate_proj={1};in.shared_up_proj={1};in.shared_down_proj={1};
  auto trace=moe(in,[](size_t id){return Expert{{1,1},{double(id+1)}};});
  require(trace.indices==std::vector<size_t>({0,1}),"expert routing");
  require(std::abs(trace.routed[0]-1.5/(1+std::exp(-1.0)))<1e-14,"expert aggregation");
  require(std::abs(trace.output[0]-2.0/(1+std::exp(-1.0)))<1e-14,"shared expert");
  require(residual({1,2},{3,4})==std::vector<double>({4,6}),"residual");
  bool rejected=false;try { top_k({1},2); } catch(const std::invalid_argument&) { rejected=true; }
  require(rejected,"topk bounds");
  std::cout<<"PASS native numerical reference\n";
 }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
