#include "../../backend/platform/cuda/cuda_resource_use.cuh"
#include <cuda_runtime.h>
#include <iostream>
using M=CudaAllocationLedger::AccessMode;
__global__ void get(const int* p,int* out){*out=*p;}
__global__ void put(int* p,int v){*p=v;}
int main(){
 int *p=nullptr,*x=nullptr,*y=nullptr,dev=0,init=42;cudaStream_t a,b,c;
 if(cudaMalloc(&p,4)||cudaMalloc(&x,4)||cudaMalloc(&y,4)||cudaMemcpy(p,&init,4,cudaMemcpyHostToDevice)||cudaStreamCreate(&a)||cudaStreamCreate(&b)||cudaStreamCreate(&c)||cudaGetDevice(&dev))return 1;
 CudaAllocationLedger l;uintptr_t owner=17;auto id=l.register_allocation(reinterpret_cast<uintptr_t>(p),owner,dev,4,true);
 CudaResourceUse r1(l,id,owner,p,dev,a,false,M::READ),r2(l,id,owner,p,dev,b,false,M::READ);
 r1.submit_scoped([&](CudaScopedAccess& z){z.launch([&](void* q,cudaStream_t s){get<<<1,1,0,s>>>(static_cast<int*>(q),x);});});r1.record();
 r2.submit_scoped([&](CudaScopedAccess& z){z.launch([&](void* q,cudaStream_t s){get<<<1,1,0,s>>>(static_cast<int*>(q),y);});});r2.record();
 CudaResourceUse w(l,id,owner,p,dev,c,false,M::WRITE);
 w.submit_scoped([](CudaScopedAccess& z){z.launch([](void* q,cudaStream_t s){put<<<1,1,0,s>>>(static_cast<int*>(q),77);});});w.record();w.complete();r2.complete();r1.complete();
 int a1=0,a2=0,final=0;cudaMemcpy(&a1,x,4,cudaMemcpyDeviceToHost);cudaMemcpy(&a2,y,4,cudaMemcpyDeviceToHost);cudaMemcpy(&final,p,4,cudaMemcpyDeviceToHost);
 if(a1!=42||a2!=42||final!=77||!l.release(id,owner,[&]{return cudaFree(p)==cudaSuccess;}))return 2;
 cudaFree(x);cudaFree(y);cudaStreamDestroy(a);cudaStreamDestroy(b);cudaStreamDestroy(c);
 std::cout<<"PASS two readers followed by automatic writer dependencies\n";
}
