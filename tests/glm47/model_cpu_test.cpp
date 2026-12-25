#include "../../src/runtime/model/glm47/model_cpu.h"
#include <iostream>
#include <stdexcept>
int main(int argc,char**argv){try {if(argc!=2)return 2;neurx::glm47::GlmCpuModel m(argv[1]);if(m.layer_count()!=47 || m.vocab_size()!=154880 || m.manifest().size()!=844)return 1;auto s=m.create_session(2);try{s->forward(154880,nullptr);return 1;}catch(const std::invalid_argument&){} if(s->position()!=0)return 1;try{m.create_session(0);return 1;}catch(const std::invalid_argument&){} try{m.create_session(2,1);return 1;}catch(const std::invalid_argument&){} std::cout<<"PASS model manifest, invalid token and context checks\n";}catch(const std::exception&e){std::cerr<<e.what()<<'\n';return 1;}}
