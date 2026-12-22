#include "../../backend/platform/cuda/cuda_resource_use.cuh"
#include <cuda_runtime.h>
#include <iostream>
#include <stdexcept>
using Mode=CudaAllocationLedger::AccessMode;
__global__ void set_value(int* p){*p=9;}
__global__ void read_value(const int* p,int* out){*out=*p;}
int main(){
 int* p=nullptr;int *o1=nullptr,*o2=nullptr;cudaStream_t a,b,c;int dev=0;
 if(cudaMalloc(&p,sizeof(int))||cudaMalloc(&o1,sizeof(int))||cudaMalloc(&o2,sizeof(int))||cudaMemset(p,0,sizeof(int))||cudaStreamCreate(&a)||cudaStreamCreate(&b)||cudaStreamCreate(&c)||cudaGetDevice(&dev))return 1;
 CudaAllocationLedger ledger;uintptr_t owner=5;auto id=ledger.register_allocation(reinterpret_cast<uintptr_t>(p),owner,dev,sizeof(int),true);
 CudaResourceUse r1(ledger,id,owner,p,dev,a,false,Mode::READ),r2(ledger,id,owner,p,dev,b,false,Mode::READ);
 bool denied=false;try{CudaResourceUse w(ledger,id,owner,p,dev,c,false,Mode::WRITE);}catch(const std::runtime_error&){denied=true;}if(!denied)return 2;
 r1.submit_scoped([&](CudaScopedAccess& x){x.launch([&](void* v,cudaStream_t st){read_value<<<1,1,0,st>>>(static_cast<int*>(v),o1);});});
 r2.submit_scoped([&](CudaScopedAccess& x){x.launch([&](void* v,cudaStream_t st){read_value<<<1,1,0,st>>>(static_cast<int*>(v),o2);});});
 r1.complete();
 denied=false;try{CudaResourceUse w(ledger,id,owner,p,dev,c,false,Mode::WRITE);}catch(const std::runtime_error&){denied=true;}if(!denied)return 3;
 r2.complete();CudaResourceUse writer(ledger,id,owner,p,dev,c,false,Mode::WRITE);
 denied=false;try{CudaResourceUse r(ledger,id,owner,p,dev,a,false,Mode::READ);}catch(const std::runtime_error&){denied=true;}if(!denied)return 4;
 denied=false;try{CudaResourceUse w2(ledger,id,owner,p,dev,a,false,Mode::WRITE);}catch(const std::runtime_error&){denied=true;}if(!denied)return 7;
 denied=false;try{CudaResourceUse legacy(ledger,id,owner,p,dev,a,false);}catch(const std::runtime_error&){denied=true;}if(!denied)return 8;
 writer.submit_scoped([](CudaScopedAccess& x){x.launch([](void* p,cudaStream_t s){set_value<<<1,1,0,s>>>(static_cast<int*>(p));});});writer.complete();
 int value=0;cudaMemcpy(&value,p,sizeof(int),cudaMemcpyDeviceToHost);if(value!=9)return 5;
 if(!ledger.release(id,owner,[&]{return cudaFree(p)==cudaSuccess;}))return 6;
 cudaFree(o1);cudaFree(o2);cudaStreamDestroy(a);cudaStreamDestroy(b);cudaStreamDestroy(c);
 std::cout<<"PASS two readers coexist and conflicting cross-stream access fails closed until verified completion\n";
}
