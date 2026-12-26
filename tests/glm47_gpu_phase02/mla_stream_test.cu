#include "../../src/runtime/model/glm47/mla_gpu_cache.h"
#include "../../backend/platform/cuda/cuda_resource_use.cuh"
#include <cuda_runtime.h>
#include <iostream>
#include <stdexcept>
#include <vector>
using namespace neurx::glm47;
static void check(cudaError_t e){if(e!=cudaSuccess)throw std::runtime_error(cudaGetErrorString(e));}
int main(){try{
 check(cudaSetDevice(0));cudaStream_t copy=nullptr,compute=nullptr;check(cudaStreamCreateWithFlags(&copy,cudaStreamNonBlocking));check(cudaStreamCreateWithFlags(&compute,cudaStreamNonBlocking));float* input=nullptr;check(cudaMalloc(&input,576*sizeof(float)));uintptr_t owner=reinterpret_cast<uintptr_t>(&input);auto& ledger=cuda_allocation_ledger();auto id=ledger.register_allocation(reinterpret_cast<uintptr_t>(input),owner,0,576*sizeof(float),true);if(!id)throw std::runtime_error("register failed");std::vector<float> host(576,0.375f);
 {
  MlaGpuCache cache(1,1,202752,0,compute);
  CudaResourceUse upload(ledger,id,owner,input,0,copy,false,CudaAllocationLedger::AccessMode::WRITE);
  upload.submit_scoped([&](CudaScopedAccess&a){a.copy_from_host(0,host.data(),host.size()*sizeof(float));});upload.record();
  cache.append(0,0,input,id,owner);upload.complete();auto snapshot=cache.read_layer(0);
  for(float x:snapshot.latent)if(x!=0.375f)throw std::runtime_error("cross-stream latent mismatch");
  for(float x:snapshot.rotary)if(x!=0.375f)throw std::runtime_error("cross-stream rotary mismatch");
 }
 if(!ledger.release(id,owner,[&]{return cudaFree(input)==cudaSuccess;}))throw std::runtime_error("release failed");check(cudaStreamDestroy(copy));check(cudaStreamDestroy(compute));std::cout<<"PASS copy-to-compute dependency and event lifetime across two CUDA streams\n";
 }catch(const std::exception&e){std::cerr<<"FAIL "<<e.what()<<'\n';return 1;}}
