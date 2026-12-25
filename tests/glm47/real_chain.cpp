#include "../../src/runtime/model/glm47/gguf_reader.h"
#include "../../src/runtime/model/glm47/q4k.h"
#include "../../src/runtime/model/glm47/cpu_backend.h"
#include <cstring>
#include <iomanip>
#include <iostream>
#include <vector>
int main(int argc,char** argv) {
 try {
  if(argc!=2) return 2;
  neurx::glm47::GgufReader r(argv[1]); const neurx::glm47::Tensor *embed=nullptr,*norm=nullptr;
  for(const auto& t:r.tensors()) { if(t.name=="token_embd.weight") embed=&t; if(t.name=="output_norm.weight") norm=&t; }
  if(!embed || !norm || embed->type!=12 || embed->dims!=std::vector<uint64_t>{2048,154880} || norm->type!=0 || norm->dims!=std::vector<uint64_t>{2048}) throw std::runtime_error("unexpected checkpoint shape or type");
  std::vector<float> x(2048),w(2048),y(2048); auto e=r.data(*embed); auto n=r.data(*norm);
  for(size_t i=0;i<8;i++) neurx::glm47::decode_q4_k(e+i*144,x.data()+i*256);
  for(size_t i=0;i<2048;i++) { uint32_t b=uint32_t(n[4*i])|(uint32_t(n[4*i+1])<<8)|(uint32_t(n[4*i+2])<<16)|(uint32_t(n[4*i+3])<<24); std::memcpy(&w[i],&b,4); }
  neurx::glm47::rms_norm(x.data(),w.data(),y.data(),y.size(),1e-5f);
  for(size_t i=0;i<y.size();i++) std::cout<<std::setprecision(9)<<x[i]<<' '<<y[i]<<'\n';
 } catch(const std::exception& e) { std::cerr<<e.what()<<'\n'; return 1; }
}
