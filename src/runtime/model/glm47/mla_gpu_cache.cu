#include "mla_gpu_cache.h"
#include "../../../../backend/platform/cuda/cuda_resource_use.cuh"
#include <cmath>
#include <mutex>
#include <stdexcept>
#include <string>
namespace neurx::glm47 {
namespace {
void check(cudaError_t s){if(s!=cudaSuccess)throw std::runtime_error(cudaGetErrorString(s));}
size_t product(size_t a,size_t b){if(b&&a>SIZE_MAX/b)throw std::invalid_argument("MLA cache size overflow");return a*b;}
__global__ void append_kernel(const float* input,float* latent,float* rotary,size_t base,size_t position){
 size_t i=size_t(blockIdx.x)*blockDim.x+threadIdx.x;
 if(i<512)latent[base*512+i]=input[i];
 if(i<32){double angle=double(position)*pow(1000000.0,-double(2*i)/64.0);double c=cos(angle),s=sin(angle);float a=input[512+2*i],b=input[512+2*i+1];rotary[base*64+2*i]=float(a*c-b*s);rotary[base*64+2*i+1]=float(a*s+b*c);}
}
}
struct MlaGpuCache::Impl {
 struct Allocation{void* p=nullptr;size_t bytes=0;CudaAllocationLedger::Id id=0;};
 size_t layers,capacity,context;int device;cudaStream_t stream;uintptr_t owner;std::vector<size_t> positions;Allocation latent,rotary;bool failed=false;mutable std::mutex mutex;
 Impl(size_t l,size_t cap,size_t ctx,int dev,cudaStream_t st):layers(l),capacity(cap),context(ctx),device(dev),stream(st),owner(reinterpret_cast<uintptr_t>(this)) {
  if(!l||l>47||!cap||!ctx||ctx>202752||cap>ctx||dev<0)throw std::invalid_argument("invalid MLA GPU cache dimensions");
  positions.assign(l,0);
  int current=-1;check(cudaGetDevice(&current));if(current!=device)throw std::invalid_argument("wrong CUDA device");
  try{allocate(latent,product(product(product(l,cap),512),sizeof(float)));allocate(rotary,product(product(product(l,cap),64),sizeof(float)));}catch(...){release_all();throw;}
 }
 void allocate(Allocation& a,size_t n){
  check(cudaMalloc(&a.p,n));a.bytes=n;
  try{a.id=cuda_allocation_ledger().register_allocation(reinterpret_cast<uintptr_t>(a.p),owner,device,n,true);}catch(...){cudaFree(a.p);a.p=nullptr;throw;}
  if(!a.id){cudaFree(a.p);a.p=nullptr;throw std::runtime_error("cache ledger registration failed");}
  CudaResourceUse use(cuda_allocation_ledger(),a.id,owner,a.p,device,stream,false,CudaAllocationLedger::AccessMode::WRITE);
  use.submit_scoped([&](CudaScopedAccess& access){access.launch([&](void* p,cudaStream_t s){check(cudaMemsetAsync(p,0,n,s));});});use.complete();
 }
 void quarantine(const char* reason)noexcept{failed=true;for(auto* a:{&latent,&rotary})if(a->id)try{cuda_allocation_ledger().quarantine(a->id,owner,reason);}catch(...){}}
 void release_all()noexcept{
  int current=-1;if(cudaGetDevice(&current)!=cudaSuccess||current!=device){quarantine("MLA device unavailable at release");return;}
  for(auto* a:{&latent,&rotary})if(a->p&&a->id){bool released=false;try{released=cuda_allocation_ledger().release(a->id,owner,[&]{return cudaFree(a->p)==cudaSuccess;});}catch(...){}if(!released)try{cuda_allocation_ledger().quarantine(a->id,owner,"MLA release not proven");}catch(...){}a->p=nullptr;}
 }
 ~Impl(){release_all();}
};
MlaGpuCache::MlaGpuCache(size_t l,size_t c,size_t x,int d,cudaStream_t s):impl_(std::make_unique<Impl>(l,c,x,d,s)){}
MlaGpuCache::~MlaGpuCache()=default;
void MlaGpuCache::append(size_t layer,size_t pos,const float* input,uint64_t id,uintptr_t owner){
 auto& v=*impl_;std::lock_guard<std::mutex> lock(v.mutex);if(v.failed)throw std::runtime_error("quarantined MLA cache");if(!input||!id||!owner||layer>=v.layers||pos!=v.positions[layer]||pos>=v.capacity||pos>=v.context)throw std::invalid_argument("invalid MLA append");
 if(!cuda_allocation_ledger().allocation_covers(id,owner,reinterpret_cast<uintptr_t>(input),v.device,576*sizeof(float)))throw std::invalid_argument("MLA input allocation too small or not owned");
 using M=CudaAllocationLedger::AccessMode;
 try{CudaResourceTransaction tx(cuda_allocation_ledger(),v.device,v.stream,{{id,owner,const_cast<float*>(input),M::READ},{v.latent.id,v.owner,v.latent.p,M::WRITE},{v.rotary.id,v.owner,v.rotary.p,M::WRITE}});
 tx.submit([&](CudaScopedGroupAccess&a){a.launch([&](void*const*p,cudaStream_t s){append_kernel<<<4,128,0,s>>>((const float*)p[0],(float*)p[1],(float*)p[2],layer*v.capacity+pos,pos);check(cudaGetLastError());});});tx.complete();v.positions[layer]++;}catch(...){v.quarantine("MLA append failed");throw;}
}
size_t MlaGpuCache::size(size_t layer)const{auto&v=*impl_;std::lock_guard<std::mutex> lock(v.mutex);if(layer>=v.layers)throw std::invalid_argument("invalid MLA layer");return v.positions[layer];}
size_t MlaGpuCache::bytes()const{auto&v=*impl_;return v.latent.bytes+v.rotary.bytes;}
MlaGpuCacheSnapshot MlaGpuCache::read_layer(size_t layer)const{
 auto&v=*impl_;std::lock_guard<std::mutex> lock(v.mutex);if(v.failed)throw std::runtime_error("quarantined MLA cache");if(layer>=v.layers)throw std::invalid_argument("invalid MLA layer");MlaGpuCacheSnapshot out;out.latent.resize(v.positions[layer]*512);out.rotary.resize(v.positions[layer]*64);
 auto copy=[&](const Impl::Allocation&a,size_t offset,void* dst,size_t bytes){if(!bytes)return;CudaResourceUse use(cuda_allocation_ledger(),a.id,v.owner,a.p,v.device,v.stream,false,CudaAllocationLedger::AccessMode::READ);use.submit_scoped([&](CudaScopedAccess& access){access.launch([&](void*p,cudaStream_t s){check(cudaMemcpyAsync(dst,static_cast<const char*>(p)+offset,bytes,cudaMemcpyDeviceToHost,s));});});use.complete();};
 try{copy(v.latent,layer*v.capacity*512*sizeof(float),out.latent.data(),out.latent.size()*sizeof(float));copy(v.rotary,layer*v.capacity*64*sizeof(float),out.rotary.data(),out.rotary.size()*sizeof(float));}catch(...){v.quarantine("MLA readback failed");throw;}return out;
}
}
