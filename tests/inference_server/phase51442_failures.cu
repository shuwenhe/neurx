#include "../../backend/platform/cuda/cuda_resource_use.cuh"
#include <cuda_runtime.h>
#include <cstdlib>
#include <iostream>
using M=CudaAllocationLedger::AccessMode;
int main(){int *a=nullptr,*b=nullptr,dev=0;cudaStream_t producer,consumer;if(cudaMalloc(&a,4)||cudaMalloc(&b,4)||cudaGetDevice(&dev)||cudaStreamCreateWithFlags(&producer,cudaStreamNonBlocking)||cudaStreamCreateWithFlags(&consumer,cudaStreamNonBlocking))return 1;
 CudaAllocationLedger l;uintptr_t owner=7;auto ai=l.register_allocation(reinterpret_cast<uintptr_t>(a),owner,dev,4,true),bi=l.register_allocation(reinterpret_cast<uintptr_t>(b),owner,dev,4,true);
 bool called=false,denied=false;
 try{CudaResourceTransaction bad(l,dev,consumer,{{ai,owner,a,M::READ},{bi+1000,owner,b,M::WRITE}});bad.submit([&](CudaScopedGroupAccess&){called=true;});}catch(const std::runtime_error&){denied=true;}
 if(!denied||called||l.lease_count(ai)!=0||l.state(ai)!=CudaAllocationLedger::State::REGISTERED)return 2;
 CudaResourceUse p(l,ai,owner,a,dev,producer,false,M::WRITE);p.submit_scoped([](CudaScopedAccess&){});p.record();
 setenv("NEURX_TEST_GROUP_WAIT_FAILURE","1",1);denied=false;
 try{CudaResourceTransaction bad(l,dev,consumer,{{ai,owner,a,M::READ},{bi,owner,b,M::WRITE}});bad.submit([&](CudaScopedGroupAccess&){called=true;});}catch(const std::runtime_error&){denied=true;}
 unsetenv("NEURX_TEST_GROUP_WAIT_FAILURE");cudaPointerAttributes x{},y{};
 if(!denied||called||l.state(ai)!=CudaAllocationLedger::State::QUARANTINED||l.state(bi)!=CudaAllocationLedger::State::QUARANTINED||cudaPointerGetAttributes(&x,a)||cudaPointerGetAttributes(&y,b)||x.type!=cudaMemoryTypeDevice||y.type!=cudaMemoryTypeDevice)return 3;
 std::cout<<"PASS stale second allocation rejected without reservation; simulated partial wait quarantines both and does not submit\n";
}
