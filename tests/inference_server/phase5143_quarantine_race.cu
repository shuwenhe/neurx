#include "../../backend/platform/cuda/cuda_resource_use.cuh"
#include <cuda_runtime.h>
#include <atomic>
#include <thread>
#include <iostream>
#include <stdexcept>
int main(){
 int* p=nullptr; if(cudaMalloc(&p,sizeof(int)))return 1; int dev=0;cudaGetDevice(&dev);
 CudaAllocationLedger ledger;uintptr_t owner=1;auto id=ledger.register_allocation(reinterpret_cast<uintptr_t>(p),owner,dev,sizeof(int),true);
 CudaResourceUse lease(ledger,id,owner,p,dev,nullptr,false);
 std::atomic<bool> entered{false},attempting{false};bool released=false;
 std::thread competitor([&]{while(!entered.load())std::this_thread::yield();attempting=true;released=ledger.release(id,owner,[&]{return cudaFree(p)==cudaSuccess;});});
 try{CudaResourceUse::submit_group({&lease},[&](CudaScopedGroupAccess&){entered=true;while(!attempting.load())std::this_thread::yield();throw std::runtime_error("simulated submission failure");});}catch(const std::runtime_error&){}
 competitor.join();cudaPointerAttributes attr{};
 if(released || ledger.state(id)!=CudaAllocationLedger::State::QUARANTINED || cudaPointerGetAttributes(&attr,p)!=cudaSuccess || attr.type!=cudaMemoryTypeDevice)return 2;
 std::cout<<"PASS concurrent release denied after simulated partial submission exception\n";
}
