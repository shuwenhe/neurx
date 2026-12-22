#include "../../backend/platform/cuda/cuda_resource_use.cuh"
#include <cuda_runtime.h>
#include <iostream>
__global__ void store_value(int* p) { *p=42; }
int main(){
  int* p=nullptr; if(cudaMalloc(&p,sizeof(int))!=cudaSuccess) return 1;
  int dev=0; cudaGetDevice(&dev); CudaAllocationLedger ledger; uintptr_t owner=1;
  auto id=ledger.register_allocation(reinterpret_cast<uintptr_t>(p),owner,dev,sizeof(int),true);
  CudaResourceUse use(ledger,id,owner,p,dev,nullptr,false);
  use.submit_scoped([](CudaScopedAccess& access){access.launch([](void* p,cudaStream_t stream){store_value<<<1,1,0,stream>>>(static_cast<int*>(p));});});
  use.record();
  if(ledger.release(id,owner,[&]{return cudaFree(p)==cudaSuccess;})){std::cerr<<"FAIL released before event completion verification\n";return 1;}
  bool rejected=false; try { use.submit_scoped([](CudaScopedAccess&){}); } catch (...) { rejected=true; }
  if(!rejected){std::cerr<<"FAIL submission accepted after event record\n";return 1;}
  use.complete();
  int result=0; if(cudaMemcpy(&result,p,sizeof(int),cudaMemcpyDeviceToHost)!=cudaSuccess || result!=42) return 1;
  if(!ledger.release(id,owner,[&]{return cudaFree(p)==cudaSuccess;})) return 1;
  std::cout<<"PASS deferred event completion prevents early release and later submission\n";
}
