#include "../../src/runtime/model/glm47/gguf_reader.h"
#include "../../src/runtime/model/glm47/q4k.h"
#include <iomanip>
#include <iostream>
int main(int argc,char** argv) { try { if(argc!=2) return 2; neurx::glm47::GgufReader r(argv[1]); for(const auto& t:r.tensors()) if(t.name=="token_embd.weight" && t.type==12) { float v[256]; neurx::glm47::decode_q4_k(r.data(t),v); for(float x:v) std::cout<<std::setprecision(9)<<x<<'\n'; return 0; } throw std::runtime_error("Q4_K embedding not found"); } catch(const std::exception& e) { std::cerr<<e.what()<<'\n'; return 1; } }
