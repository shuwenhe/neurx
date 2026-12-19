#define NEURX_TEST_LEGACY_LEDGER_APIS 1
#include "../../backend/platform/cuda/cuda_resource_use.cuh"
#include <cuda_runtime.h>
#include <iostream>
static void ck(cudaError_t e){if(e!=cudaSuccess)throw std::runtime_error(cudaGetErrorString(e));}
int main(){
  CudaAllocationLedger l; int* p=nullptr; ck(cudaMalloc(&p,sizeof(int)));
  auto id=l.register_allocation(reinterpret_cast<uintptr_t>(p),55,0,sizeof(int));
  {
    CudaResourceUse lease(l,id,55,p,0,nullptr);
    lease.submit([](void* raw,cudaStream_t s){ck(cudaMemsetAsync(raw,0,sizeof(int),s));});
  }
  cudaPointerAttributes attr{}; int frees=0;
  if(l.state(id)!=CudaAllocationLedger::State::QUARANTINED || l.release(id,55,[&]{++frees;return cudaFree(p)==cudaSuccess;}) || frees || cudaPointerGetAttributes(&attr,p)!=cudaSuccess || attr.type!=cudaMemoryTypeDevice) return 1;
  std::cout<<"PASS abandoned submitted lease quarantines and retains\n";
  int* q=nullptr; ck(cudaMalloc(&q,sizeof(int)));
  auto old=l.register_allocation(reinterpret_cast<uintptr_t>(q),66,0,sizeof(int));
  bool null_rejected=false, wrong_owner_rejected=false;
  try { CudaResourceUse invalid(l,old,66,nullptr,0,nullptr); } catch (...) {null_rejected=true;}
  try { CudaResourceUse invalid(l,old,67,q,0,nullptr); } catch (...) {wrong_owner_rejected=true;}
  if(!null_rejected || !wrong_owner_rejected || l.state(old)!=CudaAllocationLedger::State::REGISTERED) return 5;
  {
    CudaResourceUse lease(l,old,66,q,0,nullptr);
    lease.submit([](void* raw,cudaStream_t s){ck(cudaMemsetAsync(raw,0,sizeof(int),s));});
    lease.complete();
  }
  if(!l.release(old,66,[&]{return cudaFree(q)==cudaSuccess;})) return 2;
  auto next=l.register_allocation(reinterpret_cast<uintptr_t>(q),66,0,sizeof(int));
  if(!next || next==old) return 3;
  bool rejected=false;
  try { CudaResourceUse stale(l,old,66,q,0,nullptr); } catch (...) {rejected=true;}
  if(!rejected || l.state(next)!=CudaAllocationLedger::State::REGISTERED) return 4;
  std::cout<<"PASS stale generation rejected after same-address registration\n";
}
