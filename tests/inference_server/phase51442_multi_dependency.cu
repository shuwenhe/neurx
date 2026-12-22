#include "../../backend/platform/cuda/cuda_resource_use.cuh"
#include <cuda_runtime.h>
#include <iostream>
using M=CudaAllocationLedger::AccessMode;
__global__ void put(int* p,int x){*p=x;}
__global__ void add(int* a,int* b,int* out){*out=*a+*b;}
int main(){int *a=nullptr,*b=nullptr,*out=nullptr,dev=0;cudaStream_t x,y,z;if(cudaMalloc(&a,4)||cudaMalloc(&b,4)||cudaMalloc(&out,4)||cudaGetDevice(&dev)||cudaStreamCreateWithFlags(&x,cudaStreamNonBlocking)||cudaStreamCreateWithFlags(&y,cudaStreamNonBlocking)||cudaStreamCreateWithFlags(&z,cudaStreamNonBlocking))return 1;
 CudaAllocationLedger l;uintptr_t owner=14;auto ai=l.register_allocation(reinterpret_cast<uintptr_t>(a),owner,dev,4,true),bi=l.register_allocation(reinterpret_cast<uintptr_t>(b),owner,dev,4,true),oi=l.register_allocation(reinterpret_cast<uintptr_t>(out),owner,dev,4,true);
 CudaResourceUse p(l,ai,owner,a,dev,x,false,M::WRITE),q(l,bi,owner,b,dev,y,false,M::WRITE);
 p.submit_scoped([](CudaScopedAccess& v){v.launch([](void* p,cudaStream_t s){put<<<1,1,0,s>>>(static_cast<int*>(p),5);});});p.record();
 q.submit_scoped([](CudaScopedAccess& v){v.launch([](void* p,cudaStream_t s){put<<<1,1,0,s>>>(static_cast<int*>(p),7);});});q.record();
 CudaResourceTransaction t(l,dev,z,{{ai,owner,a,M::READ},{bi,owner,b,M::READ},{oi,owner,out,M::WRITE}});
 t.submit([](CudaScopedGroupAccess& v){v.launch([](void* const* p,cudaStream_t s){add<<<1,1,0,s>>>(static_cast<int*>(p[0]),static_cast<int*>(p[1]),static_cast<int*>(p[2]));});});
 if(l.release(ai,owner,[&]{return cudaFree(a)==cudaSuccess;})||l.release(bi,owner,[&]{return cudaFree(b)==cudaSuccess;}))return 2;
 t.complete();p.complete();q.complete();int value=0;if(cudaMemcpy(&value,out,4,cudaMemcpyDeviceToHost)||value!=12)return 3;
 if(!l.release(ai,owner,[&]{return cudaFree(a)==cudaSuccess;})||!l.release(bi,owner,[&]{return cudaFree(b)==cudaSuccess;})||!l.release(oi,owner,[&]{return cudaFree(out)==cudaSuccess;}))return 4;
 cudaStreamDestroy(x);cudaStreamDestroy(y);cudaStreamDestroy(z);std::cout<<"PASS three-allocation transaction waits on independent producers\n";
}
