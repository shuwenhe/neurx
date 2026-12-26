#include "../../backend/platform/cuda/cuda_resource_use.cuh"
#include <cuda_runtime.h>
#include <chrono>
#include <cstring>
#include <iostream>
#include <stdexcept>
static void check(cudaError_t e){if(e!=cudaSuccess)throw std::runtime_error(cudaGetErrorString(e));}
int main(){
 constexpr size_t bytes=64ull*1024*1024;constexpr int copies=8;void* host=nullptr;void* dev=nullptr;cudaEvent_t start=nullptr,end=nullptr;
 try{
  check(cudaSetDevice(0));check(cudaMallocHost(&host,bytes));std::memset(host,0x5a,bytes);check(cudaMalloc(&dev,bytes));uintptr_t owner=reinterpret_cast<uintptr_t>(&dev);auto& ledger=cuda_allocation_ledger();auto id=ledger.register_allocation(reinterpret_cast<uintptr_t>(dev),owner,0,bytes,true);if(!id)throw std::runtime_error("ledger register failed");
  check(cudaEventCreate(&start));check(cudaEventCreate(&end));auto begin=std::chrono::steady_clock::now();
  CudaResourceUse use(ledger,id,owner,dev,0,nullptr,false,CudaAllocationLedger::AccessMode::WRITE);
  use.submit_scoped([&](CudaScopedAccess&a){a.launch([&](void*p,cudaStream_t s){check(cudaEventRecord(start,s));for(int i=0;i<copies;i++)check(cudaMemcpyAsync(p,host,bytes,cudaMemcpyHostToDevice,s));check(cudaEventRecord(end,s));});});use.complete();
  auto finish=std::chrono::steady_clock::now();float ms=0;check(cudaEventElapsedTime(&ms,start,end));check(cudaEventDestroy(start));start=nullptr;check(cudaEventDestroy(end));end=nullptr;
  if(!ledger.release(id,owner,[&]{return cudaFree(dev)==cudaSuccess;}))throw std::runtime_error("ledger release failed");dev=nullptr;check(cudaFreeHost(host));host=nullptr;
  const double gb=double(bytes)*copies/1e9;std::cout<<"PASS H2D pinned bytes="<<size_t(bytes)*copies<<" event_ms="<<ms<<" bandwidth_GB_s="<<(gb/(ms/1000.0))<<" wall_ms="<<std::chrono::duration<double,std::milli>(finish-begin).count()<<"\n";
 }catch(const std::exception&e){std::cerr<<"FAIL "<<e.what()<<"; potentially in-flight allocations intentionally retained until process exit\n";return 1;}
}
