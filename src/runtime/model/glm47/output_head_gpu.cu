#include "output_head_gpu.h"
#include "gguf_reader.h"
#include "quant_cuda.h"
#include "../../../../backend/platform/cuda/cuda_resource_use.cuh"
#include <cuda_runtime.h>
#include <cmath>
#include <mutex>
#include <stdexcept>
#include <vector>
namespace neurx::glm47 {
namespace {
constexpr size_t H=2048,V=154880;
using Mode=CudaAllocationLedger::AccessMode;
void check(cudaError_t e){if(e!=cudaSuccess)throw std::runtime_error(cudaGetErrorString(e));}
__global__ void argmax(const float* logits,const uint8_t* allowed,uint32_t* selected){
 if(blockIdx.x||threadIdx.x)return;float best=-INFINITY;uint32_t id=UINT32_MAX;
 for(uint32_t i=0;i<V;i++){float x=logits[i];if(!isfinite(x)){*selected=UINT32_MAX;return;}if(allowed[i]&&(id==UINT32_MAX||x>best)){best=x;id=i;}}
 *selected=id;
}
struct Buffer {
 void* p=nullptr;size_t bytes;uint64_t id=0;uintptr_t owner;
 explicit Buffer(size_t n):bytes(n),owner(reinterpret_cast<uintptr_t>(this)){
  int current=-1;if(!n||cudaGetDevice(&current)!=cudaSuccess||current!=0)throw std::invalid_argument("invalid output head GPU device");check(cudaMalloc(&p,n));
  try{id=cuda_allocation_ledger().register_allocation(reinterpret_cast<uintptr_t>(p),owner,0,n,true);}catch(...){cudaFree(p);throw;}
  if(!id){cudaFree(p);throw std::runtime_error("output head registration failed");}
  try{CudaResourceUse u(cuda_allocation_ledger(),id,owner,p,0,nullptr,false,Mode::WRITE);u.submit_scoped([&](CudaScopedAccess&a){a.launch([&](void*q,cudaStream_t s){check(cudaMemsetAsync(q,0,n,s));});});u.complete();}catch(...){cuda_allocation_ledger().quarantine(id,owner,"output head initialization failed");throw;}
 }
 ~Buffer(){try{if(!cuda_allocation_ledger().release(id,owner,[&]{return cudaFree(p)==cudaSuccess;}))cuda_allocation_ledger().quarantine(id,owner,"output head release not proven");}catch(...){}}
 Buffer(const Buffer&)=delete;Buffer& operator=(const Buffer&)=delete;
 void upload(const void* src){CudaResourceUse u(cuda_allocation_ledger(),id,owner,p,0,nullptr,false,Mode::WRITE);u.submit_scoped([&](CudaScopedAccess&a){a.launch([&](void*q,cudaStream_t){check(cudaMemcpy(q,src,bytes,cudaMemcpyHostToDevice));});});u.complete();}
 CudaResourceTransaction::Request request(Mode m){return {id,owner,p,m};}
};
}
struct GlmGpuOutputHead::Impl {
 GgufReader reader;Buffer norm{H*sizeof(float)},weights{V*(H/256)*210},normalized{H*sizeof(float)};std::mutex mutex;bool failed=false;
 explicit Impl(const std::string& path):reader(path){
  if(reader.string_value("general.architecture")!="deepseek2"||reader.uint_value("deepseek2.embedding_length")!=H||reader.uint_value("deepseek2.vocab_size")!=V||std::abs(reader.float_value("deepseek2.attention.layer_norm_rms_epsilon")-1e-5)>1e-10)throw std::invalid_argument("unsupported output head metadata");
  const Tensor* n=nullptr;const Tensor* w=nullptr;for(const auto&t:reader.tensors()){if(t.name=="output_norm.weight")n=&t;if(t.name=="output.weight")w=&t;}
  if(!n||!w||n->type!=0||n->dims!=std::vector<uint64_t>{H}||n->bytes!=norm.bytes||w->type!=14||w->dims!=std::vector<uint64_t>{H,V}||w->bytes!=weights.bytes)throw std::invalid_argument("invalid output head tensors");
  norm.upload(reader.data(*n));weights.upload(reader.data(*w));
 }
 void forward(const GpuTensorBuffer& h,const GpuTensorBuffer& allowed,const GpuTensorBuffer& logits,const GpuTensorBuffer& selected){
  std::lock_guard<std::mutex> lock(mutex);if(failed)throw std::runtime_error("output head quarantined");auto& l=cuda_allocation_ledger();
  auto valid=[&](const GpuTensorBuffer& b,size_t n){return b.bytes>=n&&l.allocation_covers(b.id,b.owner,reinterpret_cast<uintptr_t>(b.pointer),0,n);};
  if(!valid(h,H*4)||!valid(allowed,V)||!valid(logits,V*4)||!valid(selected,sizeof(uint32_t))||h.id==allowed.id||h.id==logits.id||h.id==selected.id||allowed.id==logits.id||allowed.id==selected.id||logits.id==selected.id)throw std::invalid_argument("invalid output head buffer");
  try{CudaResourceTransaction tx(l,0,nullptr,{{h.id,h.owner,h.pointer,Mode::READ},{allowed.id,allowed.owner,allowed.pointer,Mode::READ},{logits.id,logits.owner,logits.pointer,Mode::WRITE},{selected.id,selected.owner,selected.pointer,Mode::WRITE},norm.request(Mode::READ),weights.request(Mode::READ),normalized.request(Mode::WRITE)});
   tx.submit([&](CudaScopedGroupAccess&a){a.launch([&](void*const*p,cudaStream_t stream){launch_rms_norm_fp32((const float*)p[0],H*4,(const float*)p[4],norm.bytes,H,1e-5f,(float*)p[6],normalized.bytes,stream);launch_quant_matmul(14,(const uint8_t*)p[5],weights.bytes,V,H,(const float*)p[6],1,normalized.bytes,(float*)p[2],V*4,stream);argmax<<<1,1,0,stream>>>((const float*)p[2],(const uint8_t*)p[1],(uint32_t*)p[3]);check(cudaGetLastError());});});tx.complete();
  }catch(...){failed=true;throw;}
 }
};
bool glm_gpu_is_stop_token(uint32_t token) noexcept {return token==154820||token==154827||token==154829;}
GlmGpuOutputHead::GlmGpuOutputHead(const std::string& p):impl_(std::make_unique<Impl>(p)){}
GlmGpuOutputHead::~GlmGpuOutputHead()=default;
void GlmGpuOutputHead::forward(const GpuTensorBuffer& h,const GpuTensorBuffer& a,const GpuTensorBuffer& l,const GpuTensorBuffer& s){impl_->forward(h,a,l,s);}
}
