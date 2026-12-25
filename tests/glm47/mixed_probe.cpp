#include "../../src/runtime/model/glm47/gguf_reader.h"
#include "../../src/runtime/model/glm47/cpu_backend.h"
#include <iomanip>
#include <iostream>
int main(int argc,char** argv) { try { if(argc!=3)return 2; neurx::glm47::GgufReader r(argv[1]); for(const auto& t:r.tensors()) if(t.name==argv[2]) { float v[256]; size_t n; if(t.type==6) { neurx::glm47::decode_q5_0(r.data(t),v);n=32; } else if(t.type==14) { neurx::glm47::decode_q6_k(r.data(t),v);n=256; } else return 2; for(size_t i=0;i<n;i++) std::cout<<std::setprecision(9)<<v[i]<<'\n'; return 0; } return 2; } catch(const std::exception& e) { std::cerr<<e.what()<<'\n';return 1; } }
