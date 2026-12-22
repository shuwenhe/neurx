#include "../../backend/platform/cuda/cuda_resource_use.cuh"
#include <cuda_runtime.h>
#include <iostream>
__global__ void produce(int* p){*p=73;}
__global__ void consume(const int* p,int* out){*out=*p+4;}
int main(){
 int *p=nullptr,*out=nullptr;cudaStream_t a,b;cudaEvent_t ready;
 if(cudaMalloc(&p,sizeof(int))||cudaMalloc(&out,sizeof(int))||cudaStreamCreate(&a)||cudaStreamCreate(&b)||cudaEventCreateWithFlags(&ready,cudaEventDisableTiming))return 1;
 int dev=0;cudaGetDevice(&dev);CudaAllocationLedger ledger;uintptr_t owner=7;
 auto pi=ledger.register_allocation(reinterpret_cast<uintptr_t>(p),owner,dev,sizeof(int),true);
 auto oi=ledger.register_allocation(reinterpret_cast<uintptr_t>(out),owner,dev,sizeof(int),true);
 CudaResourceUse writer(ledger,pi,owner,p,dev,a,false),reader(ledger,pi,owner,p,dev,b,false),result(ledger,oi,owner,out,dev,b,false);
 CudaResourceUse::submit_group({&writer},[](CudaScopedGroupAccess& g){g.launch([](void* const* x,cudaStream_t s){produce<<<1,1,0,s>>>(static_cast<int*>(x[0]));});});
 if(cudaEventRecord(ready,a)||cudaStreamWaitEvent(b,ready,0))return 2;
 CudaResourceUse::submit_group({&reader,&result},[](CudaScopedGroupAccess& g){g.launch([](void* const* x,cudaStream_t s){consume<<<1,1,0,s>>>(static_cast<int*>(x[0]),static_cast<int*>(x[1]));});});
 writer.complete();
 if(ledger.release(pi,owner,[&]{return cudaFree(p)==cudaSuccess;})){std::cerr<<"FAIL pending reader released\n";return 3;}
 reader.complete();result.complete();int value=0;cudaMemcpy(&value,out,sizeof(int),cudaMemcpyDeviceToHost);
 if(value!=77||!ledger.release(pi,owner,[&]{return cudaFree(p)==cudaSuccess;})||!ledger.release(oi,owner,[&]{return cudaFree(out)==cudaSuccess;}))return 4;
 cudaEventDestroy(ready);cudaStreamDestroy(a);cudaStreamDestroy(b);
 std::cout<<"PASS explicit cross-stream producer event and pending reader release denial\n";
}
