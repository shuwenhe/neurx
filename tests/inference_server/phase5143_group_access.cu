#include "../../backend/platform/cuda/cuda_resource_use.cuh"
#include <cuda_runtime.h>
#include <iostream>
#include <stdexcept>
__global__ void write_pair(int* a,int* b){*a=17;*b=29;}
int main(){
 int *a=nullptr,*b=nullptr; if(cudaMalloc(&a,sizeof(int))!=cudaSuccess||cudaMalloc(&b,sizeof(int))!=cudaSuccess)return 1;
 int dev=0;cudaGetDevice(&dev);CudaAllocationLedger ledger;uintptr_t owner=1;
 auto ai=ledger.register_allocation(reinterpret_cast<uintptr_t>(a),owner,dev,sizeof(int),true);
 auto bi=ledger.register_allocation(reinterpret_cast<uintptr_t>(b),owner,dev,sizeof(int),true);
 CudaResourceUse x(ledger,ai,owner,a,dev,nullptr,false),y(ledger,bi,owner,b,dev,nullptr,false);
 CudaResourceUse::submit_group({&x,&y},[](CudaScopedGroupAccess& access){access.launch([](void* const* p,cudaStream_t stream){write_pair<<<1,1,0,stream>>>(static_cast<int*>(p[0]),static_cast<int*>(p[1]));});});
 if(ledger.release(ai,owner,[&]{return cudaFree(a)==cudaSuccess;})||ledger.release(bi,owner,[&]{return cudaFree(b)==cudaSuccess;}))return 2;
 x.complete();y.complete();int av=0,bv=0;cudaMemcpy(&av,a,sizeof(int),cudaMemcpyDeviceToHost);cudaMemcpy(&bv,b,sizeof(int),cudaMemcpyDeviceToHost);
 if(av!=17||bv!=29)return 3;
 if(!ledger.release(ai,owner,[&]{return cudaFree(a)==cudaSuccess;})||!ledger.release(bi,owner,[&]{return cudaFree(b)==cudaSuccess;}))return 4;
 std::cout<<"PASS atomic scoped group submission and release\n";
 int *c=nullptr,*d=nullptr;cudaMalloc(&c,sizeof(int));cudaMalloc(&d,sizeof(int));
 auto ci=ledger.register_allocation(reinterpret_cast<uintptr_t>(c),owner,dev,sizeof(int),true);
 auto di=ledger.register_allocation(reinterpret_cast<uintptr_t>(d),owner,dev,sizeof(int),true);
 {
 CudaResourceUse u(ledger,ci,owner,c,dev,nullptr,false),v(ledger,di,owner,d,dev,nullptr,false);
 bool duplicate=false;try{CudaResourceUse::submit_group({&u,&u},[](CudaScopedGroupAccess&){});}catch(const std::logic_error&){duplicate=true;}
 if(!duplicate)return 5;
 bool threw=false;try{CudaResourceUse::submit_group({&u,&v},[](CudaScopedGroupAccess&){throw std::runtime_error("simulated submission failure");});}catch(const std::runtime_error&){threw=true;}
 if(!threw||ledger.state(ci)!=CudaAllocationLedger::State::QUARANTINED||ledger.state(di)!=CudaAllocationLedger::State::QUARANTINED)return 6;
 cudaPointerAttributes ca{},da{};
 if(cudaPointerGetAttributes(&ca,c)!=cudaSuccess||cudaPointerGetAttributes(&da,d)!=cudaSuccess||ca.type!=cudaMemoryTypeDevice||da.type!=cudaMemoryTypeDevice)return 7;
 }
 std::cout<<"PASS simulated group exception quarantines both actual device allocations; duplicate rejected\n";
}
