#include "../../backend/platform/cuda/cuda_resource_use.cuh"
#include <cuda_runtime.h>
#include <cstdlib>
#include <iostream>
#include <stdexcept>
using M=CudaAllocationLedger::AccessMode;
int main(){int* p=nullptr,dev=0;cudaStream_t a,b,c;if(cudaMalloc(&p,4)||cudaGetDevice(&dev)||cudaStreamCreate(&a)||cudaStreamCreate(&b)||cudaStreamCreate(&c))return 1;
 CudaAllocationLedger l;uintptr_t owner=19;auto id=l.register_allocation(reinterpret_cast<uintptr_t>(p),owner,dev,4,true);
 CudaResourceUse r1(l,id,owner,p,dev,a,false,M::READ),r2(l,id,owner,p,dev,b,false,M::READ);
 r1.submit_scoped([](CudaScopedAccess&){});r1.record();r2.submit_scoped([](CudaScopedAccess&){});r2.record();
 setenv("NEURX_TEST_AUTO_WAIT_PARTIAL_FAILURE","1",1);bool threw=false;
 try{CudaResourceUse writer(l,id,owner,p,dev,c,false,M::WRITE);}catch(const std::runtime_error&){threw=true;}
 unsetenv("NEURX_TEST_AUTO_WAIT_PARTIAL_FAILURE");cudaPointerAttributes attr{};
 if(!threw||l.state(id)!=CudaAllocationLedger::State::QUARANTINED||cudaPointerGetAttributes(&attr,p)!=cudaSuccess||attr.type!=cudaMemoryTypeDevice)return 2;
 std::cout<<"PASS simulated failure after first event wait quarantines retained device allocation\n";
}
