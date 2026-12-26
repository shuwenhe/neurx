#include "../../src/runtime/model/glm47/decoder_gpu.h"
#include "../../backend/platform/cuda/cuda_resource_use.cuh"
#include <cuda_runtime.h>
#include <cstdlib>
#include <iostream>
#include <stdexcept>
using namespace neurx::glm47;
void check(cudaError_t e){if(e!=cudaSuccess)throw std::runtime_error(cudaGetErrorString(e));}
struct Buffer{void*p=nullptr;uint64_t id=0;uintptr_t owner;Buffer():owner(reinterpret_cast<uintptr_t>(this)){check(cudaMalloc(&p,8192));id=cuda_allocation_ledger().register_allocation(reinterpret_cast<uintptr_t>(p),owner,0,8192,true);if(!id)throw std::runtime_error("register");CudaResourceUse u(cuda_allocation_ledger(),id,owner,p,0,nullptr,false,CudaAllocationLedger::AccessMode::WRITE);u.submit_scoped([&](CudaScopedAccess&a){a.launch([&](void*q,cudaStream_t s){check(cudaMemsetAsync(q,0,8192,s));});});u.complete();}~Buffer(){try{if(!cuda_allocation_ledger().release(id,owner,[&]{return cudaFree(p)==cudaSuccess;}))cuda_allocation_ledger().quarantine(id,owner,"failure test cleanup");}catch(...){}}GpuTensorBuffer view(){return{id,owner,p,8192};}};
int main(int argc,char**argv){try{if(argc!=2)return 2;check(cudaSetDevice(0));GlmGpuDecoder decoder(argv[1],2,2);Buffer in,out;setenv("NEURX_TEST_GROUP_RECORD_FAILURE","1",1);bool caught=false;try{decoder.forward_next(in.view(),out.view());}catch(const std::exception&){caught=true;}unsetenv("NEURX_TEST_GROUP_RECORD_FAILURE");if(!caught||decoder.position()!=0||cuda_allocation_ledger().state(in.id)!=CudaAllocationLedger::State::QUARANTINED)throw std::runtime_error("submission failure not quarantined");bool denied=false;try{decoder.reset();}catch(const std::runtime_error&){denied=true;}if(!denied)throw std::runtime_error("failed decoder reset accepted");std::cout<<"PASS cached decoder submission failure quarantines input, does not advance position, and prevents reset\n";}catch(const std::exception&e){std::cerr<<"FAIL "<<e.what()<<'\n';return 1;}}
