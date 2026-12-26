#include "expert_cuda_cache.h"
#include <algorithm>
#include <cstring>
#include <mutex>
#include <stdexcept>
#include <string>
#include <vector>
namespace neurx::glm47 {
namespace {constexpr size_t GS=1769472,US=1769472,DS=2580480,SLICE=GS+US+DS;void check(cudaError_t e){if(e!=cudaSuccess)throw std::runtime_error(cudaGetErrorString(e));}}
struct ExpertCudaCache::Impl {
 struct Slot{void*p=nullptr;uint64_t id=0;size_t layer=0,expert=0;uint64_t last=0;bool valid=false;};
 const GgufReader& reader;int device;cudaStream_t stream;uintptr_t owner;void* staging=nullptr;std::vector<Slot> slots;uint64_t clock=0;ExpertCudaCacheStats counters;bool failed=false;mutable std::mutex mutex;
 Impl(const GgufReader&r,size_t count,int d,cudaStream_t s):reader(r),device(d),stream(s),owner(reinterpret_cast<uintptr_t>(this)){
  if(!count||count>64||d<0)throw std::invalid_argument("invalid expert cache capacity");int current=-1;check(cudaGetDevice(&current));if(current!=d)throw std::invalid_argument("wrong CUDA device");
  size_t available=0,total=0;check(cudaMemGetInfo(&available,&total));if(count>available/SLICE)throw std::invalid_argument("expert cache exceeds currently free device memory");slots.resize(count);
  try{check(cudaHostAlloc(&staging,SLICE,cudaHostAllocDefault));for(auto&x:slots){check(cudaMalloc(&x.p,SLICE));try{x.id=cuda_allocation_ledger().register_allocation(reinterpret_cast<uintptr_t>(x.p),owner,device,SLICE,true);}catch(...){cudaFree(x.p);x.p=nullptr;throw;}if(!x.id){cudaFree(x.p);x.p=nullptr;throw std::runtime_error("expert cache ledger registration failed");}CudaResourceUse u(cuda_allocation_ledger(),x.id,owner,x.p,device,stream,false,CudaAllocationLedger::AccessMode::WRITE);u.submit_scoped([&](CudaScopedAccess&a){a.launch([&](void*p,cudaStream_t st){check(cudaMemsetAsync(p,0,SLICE,st));});});u.complete();}}
  catch(...){failed=true;release_all();throw;}
 }
 const Tensor& tensor(const std::string& name,uint32_t type,const std::vector<uint64_t>& dims)const{for(const auto&t:reader.tensors())if(t.name==name){if(t.type!=type||t.dims!=dims)throw std::invalid_argument("invalid expert tensor metadata");return t;}throw std::invalid_argument("missing expert tensor");}
 void quarantine()noexcept{failed=true;for(auto&x:slots)if(x.id)try{cuda_allocation_ledger().quarantine(x.id,owner,"expert cache uncertainty");}catch(...){}}
 void release_all()noexcept{int current=-1;if(cudaGetDevice(&current)!=cudaSuccess||current!=device){quarantine();return;}for(auto&x:slots)if(x.p&&x.id){bool ok=false;try{ok=cuda_allocation_ledger().release(x.id,owner,[&]{return cudaFree(x.p)==cudaSuccess;});}catch(...){}if(!ok){failed=true;try{cuda_allocation_ledger().quarantine(x.id,owner,"expert cache release not proven");}catch(...){}}x.p=nullptr;}if(staging&&!failed){if(cudaFreeHost(staging)!=cudaSuccess)failed=true;else staging=nullptr;}}
 ~Impl(){release_all();}
};
ExpertCudaCache::ExpertCudaCache(const GgufReader&r,size_t n,int d,cudaStream_t s):impl_(std::make_unique<Impl>(r,n,d,s)){}
ExpertCudaCache::~ExpertCudaCache()=default;
void ExpertCudaCache::with_expert_group(size_t layer,size_t expert,const std::vector<CudaResourceTransaction::Request>& buffers,const std::function<void(void*const*,cudaStream_t)>& use){auto&v=*impl_;std::lock_guard<std::mutex> lock(v.mutex);if(v.failed)throw std::runtime_error("quarantined expert cache");if(!use||layer<1||layer>=47||expert>=64)throw std::invalid_argument("invalid expert selection");
 auto it=std::find_if(v.slots.begin(),v.slots.end(),[&](const Impl::Slot&s){return s.valid&&s.layer==layer&&s.expert==expert;});
 if(it!=v.slots.end())v.counters.hits++;else{
  auto base="blk."+std::to_string(layer)+".";auto&g=v.tensor(base+"ffn_gate_exps.weight",12,{2048,1536,64});auto&u=v.tensor(base+"ffn_up_exps.weight",12,{2048,1536,64});const Tensor* down=nullptr;for(const auto& t:v.reader.tensors())if(t.name==base+"ffn_down_exps.weight")down=&t;if(!down || (down->type!=12 && down->type!=14) || down->dims!=std::vector<uint64_t>{1536,2048,64})throw std::invalid_argument("invalid expert down tensor metadata");auto&d=*down;size_t down_bytes=d.type==12?1769472:DS;size_t used=GS+US+down_bytes;if(d.bytes!=64*down_bytes)throw std::invalid_argument("invalid expert down tensor size");
  it=std::min_element(v.slots.begin(),v.slots.end(),[](const Impl::Slot&a,const Impl::Slot&b){if(a.valid!=b.valid)return !a.valid;return a.last<b.last;});bool evict=it->valid;it->valid=false;
  auto* p=static_cast<uint8_t*>(v.staging);std::memcpy(p,v.reader.data(g)+expert*GS,GS);std::memcpy(p+GS,v.reader.data(u)+expert*US,US);std::memcpy(p+GS+US,v.reader.data(d)+expert*down_bytes,down_bytes);
  try{CudaResourceUse upload(cuda_allocation_ledger(),it->id,v.owner,it->p,v.device,v.stream,false,CudaAllocationLedger::AccessMode::WRITE);upload.submit_scoped([&](CudaScopedAccess&a){a.copy_from_host(0,v.staging,used);});upload.complete();}catch(...){v.quarantine();throw;}
  it->layer=layer;it->expert=expert;it->valid=true;v.counters.misses++;v.counters.evictions+=evict;v.counters.bytes_transferred+=used;
 }
 it->last=++v.clock;
 try{std::vector<CudaResourceTransaction::Request> requests{{it->id,v.owner,it->p,CudaAllocationLedger::AccessMode::READ}};requests.insert(requests.end(),buffers.begin(),buffers.end());CudaResourceTransaction tx(cuda_allocation_ledger(),v.device,v.stream,requests);tx.submit([&](CudaScopedGroupAccess&a){a.launch([&](void*const*p,cudaStream_t s){use(p,s);});});tx.complete();}catch(...){v.quarantine();throw;}
}
void ExpertCudaCache::with_expert(size_t layer,size_t expert,const std::function<void(const void*,cudaStream_t)>& use){if(!use)throw std::invalid_argument("invalid expert callback");with_expert_group(layer,expert,{},[&](void*const*p,cudaStream_t s){use(p[0],s);});}
ExpertCudaCacheStats ExpertCudaCache::stats()const{auto&v=*impl_;std::lock_guard<std::mutex> lock(v.mutex);return v.counters;}
}
