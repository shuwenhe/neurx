#include "../../src/runtime/model/glm47/expert_cuda_cache.h"
#include "../../src/runtime/model/glm47/gguf_reader.h"
#include <iostream>
#include <stdexcept>
using namespace neurx::glm47;
int main(int argc,char**argv){try{if(argc!=2)return 2;GgufReader reader(argv[1]);ExpertCudaCache cache(reader,1,0,nullptr);bool caught=false;try{cache.with_expert(1,0,[](const void*,cudaStream_t){throw std::runtime_error("injected consumer failure");});}catch(const std::exception&){caught=true;}if(!caught)throw std::runtime_error("failure not propagated");bool denied=false;try{cache.with_expert(1,0,[](const void*,cudaStream_t){});}catch(const std::runtime_error&){denied=true;}if(!denied)throw std::runtime_error("quarantined cache allowed reuse");std::cout<<"PASS consumer exception quarantines cache and denies reuse\n";}catch(const std::exception&e){std::cerr<<"FAIL "<<e.what()<<'\n';return 1;}}
