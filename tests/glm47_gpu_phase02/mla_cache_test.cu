#include "../../src/runtime/model/glm47/mla_gpu_cache.h"
#include "../../src/runtime/model/glm47/mla_cpu.h"
#include "../../backend/platform/cuda/cuda_resource_use.cuh"
#include <cuda_runtime.h>
#include <cmath>
#include <iostream>
#include <stdexcept>
#include <vector>
using namespace neurx::glm47;
static void check(cudaError_t e){if(e!=cudaSuccess)throw std::runtime_error(cudaGetErrorString(e));}
int main(){try{
 check(cudaSetDevice(0));
 for(auto shape:std::vector<std::vector<size_t>>{{0,1,202752},{48,1,202752},{1,0,202752},{1,2,1},{1,1,202753}}){bool denied=false;try{MlaGpuCache bad(shape[0],shape[1],shape[2],0,nullptr);}catch(const std::invalid_argument&){denied=true;}if(!denied)throw std::runtime_error("invalid capacity accepted");}
 std::vector<float> input(576);for(size_t i=0;i<input.size();i++)input[i]=float(int(i%47)-23)/19;
 float* dev=nullptr;check(cudaMalloc(&dev,input.size()*sizeof(float)));uintptr_t owner=reinterpret_cast<uintptr_t>(&dev);auto& ledger=cuda_allocation_ledger();auto id=ledger.register_allocation(reinterpret_cast<uintptr_t>(dev),owner,0,input.size()*sizeof(float),true);if(!id)throw std::runtime_error("register failed");
 {CudaResourceUse use(ledger,id,owner,dev,0,nullptr,false,CudaAllocationLedger::AccessMode::WRITE);use.submit_scoped([&](CudaScopedAccess&a){a.copy_from_host(0,input.data(),input.size()*sizeof(float));});use.complete();}
 if(!ledger.allocation_covers(id,owner,reinterpret_cast<uintptr_t>(dev),0,input.size()*sizeof(float)))throw std::runtime_error("ledger size lookup failed");
 if(ledger.allocation_covers(id,owner,reinterpret_cast<uintptr_t>(dev),0,input.size()*sizeof(float)+1))throw std::runtime_error("ledger accepted oversized range");
 {
  float* small=nullptr;check(cudaMalloc(&small,4*sizeof(float)));uintptr_t small_owner=reinterpret_cast<uintptr_t>(&small);auto small_id=ledger.register_allocation(reinterpret_cast<uintptr_t>(small),small_owner,0,4*sizeof(float),true);if(!small_id)throw std::runtime_error("small allocation registration failed");
  {CudaResourceUse use(ledger,small_id,small_owner,small,0,nullptr,false,CudaAllocationLedger::AccessMode::WRITE);use.submit_scoped([&](CudaScopedAccess&a){a.launch([&](void*q,cudaStream_t s){check(cudaMemsetAsync(q,0,4*sizeof(float),s));});});use.complete();}
  {MlaGpuCache short_cache(1,1,202752,0,nullptr);bool denied=false;try{short_cache.append(0,0,small,small_id,small_owner);}catch(const std::invalid_argument&){denied=true;}if(!denied||short_cache.size(0)!=0)throw std::runtime_error("short input accepted");}
  if(!ledger.release(small_id,small_owner,[&]{return cudaFree(small)==cudaSuccess;}))throw std::runtime_error("small input release failed");
 }
 {
  MlaGpuCache cache(2,3,202752,0,nullptr);
  for(size_t layer=0;layer<2;layer++)for(size_t pos=0;pos<3;pos++)cache.append(layer,pos,dev,id,owner);
  auto v=cache.read_layer(1);if(v.latent.size()!=3*512||v.rotary.size()!=3*64)throw std::runtime_error("invalid sizes");float maxerr=0;
  for(size_t pos=0;pos<3;pos++){std::vector<float> expected(input.begin()+512,input.end());rope_interleaved(expected.data(),64,pos,1000000.);for(size_t i=0;i<512;i++)if(v.latent[pos*512+i]!=input[i])throw std::runtime_error("latent mismatch");for(size_t i=0;i<64;i++){float e=std::fabs(v.rotary[pos*64+i]-expected[i]);maxerr=std::max(maxerr,e);if(e>1e-6f)throw std::runtime_error("rotary mismatch");}}
  for(auto args:std::vector<std::pair<size_t,size_t>>{{0,3},{2,0},{1,0}}){bool bad=false;try{cache.append(args.first,args.second,dev,id,owner);}catch(const std::invalid_argument&){bad=true;}if(!bad)throw std::runtime_error("invalid position accepted");}
  if(cache.size(1)!=3 || cache.bytes()!=2*3*576*sizeof(float))throw std::runtime_error("capacity error");
  std::cout<<"PASS 2 layers, 3 incremental positions, CPU RoPE comparison, capacity/index rejection, bytes="<<cache.bytes()<<" max_error="<<maxerr<<"\n";
 }
 if(!ledger.release(id,owner,[&]{return cudaFree(dev)==cudaSuccess;}))throw std::runtime_error("input release failed");
 }catch(const std::exception&e){std::cerr<<"FAIL "<<e.what()<<'\n';return 1;}}
