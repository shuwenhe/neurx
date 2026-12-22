#include "../../backend/platform/cuda/cuda_resource_use.cuh"
#include <cuda_runtime.h>
#include <cstdlib>
#include <iostream>
using M=CudaAllocationLedger::AccessMode;
int main(){int *a=nullptr,*b=nullptr,dev=0;cudaStream_t s;if(cudaMalloc(&a,4)||cudaMalloc(&b,4)||cudaGetDevice(&dev)||cudaStreamCreateWithFlags(&s,cudaStreamNonBlocking))return 1;
 CudaAllocationLedger l;uintptr_t owner=11;auto ai=l.register_allocation(reinterpret_cast<uintptr_t>(a),owner,dev,4,true),bi=l.register_allocation(reinterpret_cast<uintptr_t>(b),owner,dev,4,true);
 CudaResourceTransaction t(l,dev,s,{{ai,owner,a,M::WRITE},{bi,owner,b,M::WRITE}});bool called=false,threw=false;setenv("NEURX_TEST_GROUP_RECORD_FAILURE","1",1);
 try{t.submit([&](CudaScopedGroupAccess& z){called=true;z.launch([](void* const* p,cudaStream_t stream){cudaMemsetAsync(p[0],0,4,stream);cudaMemsetAsync(p[1],0,4,stream);});});}catch(...){threw=true;}
 unsetenv("NEURX_TEST_GROUP_RECORD_FAILURE");cudaPointerAttributes x{},y{};
 if(!called||!threw||l.state(ai)!=CudaAllocationLedger::State::QUARANTINED||l.state(bi)!=CudaAllocationLedger::State::QUARANTINED||cudaPointerGetAttributes(&x,a)||cudaPointerGetAttributes(&y,b)||x.type!=cudaMemoryTypeDevice||y.type!=cudaMemoryTypeDevice)return 2;
 std::cout<<"PASS simulated post-submission event-record failure quarantines both allocations\n";
}
