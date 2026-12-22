#include "../../backend/platform/cuda/cuda_resource_use.cuh"
#include <cuda_runtime.h>
#include <atomic>
#include <thread>
#include <iostream>
using Mode=CudaAllocationLedger::AccessMode;
__global__ void set(int* p,int v){*p=v;}
__global__ void read(const int* p,int* out){*out=*p;}
int main(){
 int *p=nullptr,*out=nullptr,dev=0;cudaStream_t a,b;
 if(cudaMalloc(&p,sizeof(int))||cudaMalloc(&out,sizeof(int))||cudaStreamCreate(&a)||cudaStreamCreate(&b)||cudaGetDevice(&dev))return 1;
 CudaAllocationLedger ledger;uintptr_t owner=3;auto id=ledger.register_allocation(reinterpret_cast<uintptr_t>(p),owner,dev,sizeof(int),true);
 for(int i=1;i<=40;i++){
  CudaResourceUse writer(ledger,id,owner,p,dev,a,false,Mode::WRITE);
  writer.submit_scoped([&](CudaScopedAccess& x){x.launch([&](void* v,cudaStream_t s){set<<<1,1,0,s>>>(static_cast<int*>(v),i);});});writer.record();
  std::atomic<bool> go{false};std::atomic<bool> ok{true};
  std::thread complete([&]{cudaSetDevice(dev);while(!go.load())std::this_thread::yield();try{writer.complete();}catch(...){ok=false;}});
  go=true;
  try{
   CudaResourceUse reader(ledger,id,owner,p,dev,b,false,Mode::READ);
   reader.submit_scoped([&](CudaScopedAccess& x){x.launch([&](void* v,cudaStream_t s){read<<<1,1,0,s>>>(static_cast<int*>(v),out);});});reader.complete();
  }catch(...){ok=false;}
  complete.join();int got=0;if(cudaMemcpy(&got,out,sizeof(int),cudaMemcpyDeviceToHost)||!ok.load()||got!=i)return 2;
 }
 if(!ledger.release(id,owner,[&]{return cudaFree(p)==cudaSuccess;}))return 3;
 cudaFree(out);cudaStreamDestroy(a);cudaStreamDestroy(b);
 std::cout<<"PASS 40 completion-versus-dependency registration races with verified CUDA values\n";
}
