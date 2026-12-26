#include "../../src/runtime/model/glm47/expert_cuda_cache.h"
#include <cuda_runtime.h>
#include <iostream>
#include <stdexcept>
using namespace neurx::glm47;
int main(int argc,char**argv){try{
 if(argc!=2)return 2;
 if(cudaSetDevice(0)!=cudaSuccess)throw std::runtime_error("set device");
 GgufReader reader(argv[1]); ExpertCudaCache cache(reader,1,0,nullptr);
 void* workspace=nullptr; if(cudaMalloc(&workspace,4096)!=cudaSuccess)throw std::runtime_error("allocation");
 uintptr_t owner=reinterpret_cast<uintptr_t>(&workspace); auto& ledger=cuda_allocation_ledger();
 auto id=ledger.register_allocation(reinterpret_cast<uintptr_t>(workspace),owner,0,4096,true);
 if(!id)throw std::runtime_error("registration"); bool caught=false;
 try {cache.with_expert_group(1,0,{{id,owner,workspace,CudaAllocationLedger::AccessMode::WRITE}},[](void*const*p,cudaStream_t stream){
   if(cudaMemsetAsync(p[1],0,4096,stream)!=cudaSuccess)throw std::runtime_error("launch");
   throw std::runtime_error("injected failure after submission");
 });} catch(const std::exception&) {caught=true;}
 if(!caught)throw std::runtime_error("failure not propagated");
 bool freed=false; if(ledger.release(id,owner,[&]{freed=true;return cudaFree(workspace)==cudaSuccess;}))throw std::runtime_error("unsafe workspace release");
 if(freed)throw std::runtime_error("workspace free callback invoked");
 bool denied=false;try{cache.with_expert(1,0,[](const void*,cudaStream_t){});}catch(const std::runtime_error&){denied=true;}
 if(!denied)throw std::runtime_error("quarantined cache reused");
 std::cout<<"PASS post-submission failure quarantines expert and workspace; release and reuse denied\n";
 }catch(const std::exception&e){std::cerr<<"FAIL "<<e.what()<<'\n';return 1;}}
