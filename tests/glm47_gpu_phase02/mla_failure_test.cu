#include "../../src/runtime/model/glm47/mla_gpu_cache.h"
#include "../../backend/platform/cuda/cuda_resource_use.cuh"
#include <cuda_runtime.h>
#include <cstdlib>
#include <iostream>
#include <stdexcept>
using namespace neurx::glm47;
static void check(cudaError_t e){if(e!=cudaSuccess)throw std::runtime_error(cudaGetErrorString(e));}
int main(){try{
 check(cudaSetDevice(0));float* p=nullptr;check(cudaMalloc(&p,576*sizeof(float)));uintptr_t owner=reinterpret_cast<uintptr_t>(&p);auto& ledger=cuda_allocation_ledger();auto id=ledger.register_allocation(reinterpret_cast<uintptr_t>(p),owner,0,576*sizeof(float),true);if(!id)throw std::runtime_error("registration failed");
 {CudaResourceUse init(ledger,id,owner,p,0,nullptr,false,CudaAllocationLedger::AccessMode::WRITE);init.submit_scoped([&](CudaScopedAccess&a){a.launch([&](void*q,cudaStream_t s){check(cudaMemsetAsync(q,0,576*sizeof(float),s));});});init.complete();}
 {MlaGpuCache cache(1,2,202752,0,nullptr);setenv("NEURX_TEST_GROUP_RECORD_FAILURE","1",1);bool caught=false;try{cache.append(0,0,p,id,owner);}catch(const std::exception&){caught=true;}unsetenv("NEURX_TEST_GROUP_RECORD_FAILURE");if(!caught)throw std::runtime_error("missing injected failure");
  if(ledger.state(id)!=CudaAllocationLedger::State::QUARANTINED)throw std::runtime_error("input not quarantined");if(ledger.release(id,owner,[&]{return cudaFree(p)==cudaSuccess;}))throw std::runtime_error("unsafe release accepted");bool denied=false;try{cache.append(0,0,p,id,owner);}catch(const std::exception&){denied=true;}if(!denied)throw std::runtime_error("cache reuse accepted");}
 std::cout<<"PASS injected partial event-record failure quarantines input and cache; release and reuse denied\n";
 }catch(const std::exception&e){std::cerr<<"FAIL "<<e.what()<<'\n';return 1;}}
