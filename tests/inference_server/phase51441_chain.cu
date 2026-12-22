#include "../../backend/platform/cuda/cuda_resource_use.cuh"
#include <cuda_runtime.h>
#include <iostream>
using Mode=CudaAllocationLedger::AccessMode;
__global__ void put(int* p,int v){*p=v;}
__global__ void snapshot(int* p,int* out){*out=*p;}
int main(){
 int *p=nullptr,*out=nullptr,device=0;cudaStream_t a,b,c;
 if(cudaMalloc(&p,sizeof(int))||cudaMalloc(&out,sizeof(int))||cudaStreamCreate(&a)||cudaStreamCreate(&b)||cudaStreamCreate(&c)||cudaGetDevice(&device))return 1;
 CudaAllocationLedger ledger;uintptr_t owner=9;auto id=ledger.register_allocation(reinterpret_cast<uintptr_t>(p),owner,device,sizeof(int),true);
 CudaResourceUse w1(ledger,id,owner,p,device,a,false,Mode::WRITE);
 w1.submit_scoped([](CudaScopedAccess& x){x.launch([](void* q,cudaStream_t s){put<<<1,1,0,s>>>(static_cast<int*>(q),11);});});w1.record();
 CudaResourceUse reader(ledger,id,owner,p,device,b,false,Mode::READ);
 reader.submit_scoped([&](CudaScopedAccess& x){x.launch([&](void* q,cudaStream_t s){snapshot<<<1,1,0,s>>>(static_cast<int*>(q),out);});});reader.record();
 CudaResourceUse w2(ledger,id,owner,p,device,c,false,Mode::WRITE);
 w2.submit_scoped([](CudaScopedAccess& x){x.launch([](void* q,cudaStream_t s){put<<<1,1,0,s>>>(static_cast<int*>(q),22);});});w2.record();
 if(ledger.release(id,owner,[&]{return cudaFree(p)==cudaSuccess;}))return 2;
 w2.complete();reader.complete();w1.complete();int observed=0,final=0;
 cudaMemcpy(&observed,out,sizeof(int),cudaMemcpyDeviceToHost);cudaMemcpy(&final,p,sizeof(int),cudaMemcpyDeviceToHost);
 if(observed!=11||final!=22||!ledger.release(id,owner,[&]{return cudaFree(p)==cudaSuccess;}))return 3;
 cudaFree(out);cudaStreamDestroy(a);cudaStreamDestroy(b);cudaStreamDestroy(c);
 std::cout<<"PASS automatic writer-reader-writer dependencies across three streams\n";
}
