#include "../../backend/platform/cuda/cuda_resource_use.cuh"
#include <cuda_runtime.h>
#include <iostream>
using M=CudaAllocationLedger::AccessMode;
__global__ void sum(int* a,int* b){*b=*a+1;}
int main(){
 int *a=nullptr,*b=nullptr,dev=0,init=41;cudaStream_t stream;
 if(cudaMalloc(&a,4)||cudaMalloc(&b,4)||cudaMemcpy(a,&init,4,cudaMemcpyHostToDevice)||cudaGetDevice(&dev)||cudaStreamCreateWithFlags(&stream,cudaStreamNonBlocking))return 1;
 CudaAllocationLedger l;uintptr_t owner=7;
 auto ai=l.register_allocation(reinterpret_cast<uintptr_t>(a),owner,dev,4,true);auto bi=l.register_allocation(reinterpret_cast<uintptr_t>(b),owner,dev,4,true);
 CudaResourceTransaction txn(l,dev,stream,{{ai,owner,a,M::READ},{bi,owner,b,M::WRITE}});
 bool called=false;
 txn.submit([&](CudaScopedGroupAccess& access){called=true;access.launch([](void* const* p,cudaStream_t s){sum<<<1,1,0,s>>>(static_cast<int*>(p[0]),static_cast<int*>(p[1]));});});
 if(!called||l.release(ai,owner,[&]{return cudaFree(a)==cudaSuccess;})||l.release(bi,owner,[&]{return cudaFree(b)==cudaSuccess;}))return 2;
 txn.complete();int result=0;if(cudaMemcpy(&result,b,4,cudaMemcpyDeviceToHost)||result!=42)return 3;
 if(!l.release(ai,owner,[&]{return cudaFree(a)==cudaSuccess;})||!l.release(bi,owner,[&]{return cudaFree(b)==cudaSuccess;}))return 4;
 cudaStreamDestroy(stream);std::cout<<"PASS grouped allocation reservations and verified release\n";
}
