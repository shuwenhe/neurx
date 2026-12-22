#include "../../backend/platform/cuda/cuda_resource_use.cuh"
#include <cuda_runtime.h>
#include <iostream>
#include <stdexcept>
using Mode=CudaAllocationLedger::AccessMode;
__global__ void produce(int* p){*p=37;}
__global__ void consume(const int* p,int* out){*out=*p+5;}
int main(){
 int *p=nullptr,*out=nullptr,dev=0;cudaStream_t a,b;
 if(cudaMalloc(&p,sizeof(int))||cudaMalloc(&out,sizeof(int))||cudaStreamCreate(&a)||cudaStreamCreate(&b)||cudaGetDevice(&dev))return 1;
 CudaAllocationLedger ledger;uintptr_t owner=3;auto id=ledger.register_allocation(reinterpret_cast<uintptr_t>(p),owner,dev,sizeof(int),true);
 CudaResourceUse writer(ledger,id,owner,p,dev,a,false,Mode::WRITE);

 writer.submit_scoped([](CudaScopedAccess& x){x.launch([](void* p,cudaStream_t st){produce<<<1,1,0,st>>>(static_cast<int*>(p));});});writer.record();
 try{
  CudaResourceUse reader(ledger,id,owner,p,dev,b,false,Mode::READ);
  reader.submit_scoped([&](CudaScopedAccess& x){x.launch([&](void* p,cudaStream_t st){consume<<<1,1,0,st>>>(static_cast<int*>(p),out);});});reader.record();
  writer.complete();reader.complete();
 }catch(const std::exception& e){std::cerr<<"FAIL automatic dependency denied: "<<e.what()<<'\n';return 4;}
 int value=0;cudaMemcpy(&value,out,sizeof(int),cudaMemcpyDeviceToHost);
 if(value!=42||!ledger.release(id,owner,[&]{return cudaFree(p)==cudaSuccess;}))return 5;
 cudaFree(out);cudaStreamDestroy(a);cudaStreamDestroy(b);
 std::cout<<"PASS automatic cross-stream writer-to-reader event wait\n";
}
