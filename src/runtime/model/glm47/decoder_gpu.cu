#include "decoder_gpu.h"
#include "expert_cuda_cache.h"
#include "layer_cuda_component.h"
#include "mla_attention_cuda.h"
#include "moe_cuda_component.h"
#include "quant_cuda.h"
#include "model_cpu.h"
#include "../../../../backend/platform/cuda/cuda_resource_use.cuh"
#include <cuda_runtime.h>
#include <algorithm>
#include <cmath>
#include <cstring>
#include <mutex>
#include <stdexcept>
#include <vector>
namespace neurx::glm47 {
namespace {
constexpr size_t H=2048, H_BYTES=H*sizeof(float), GS=1769472, US=1769472, DS_Q4=1769472, DS_Q6=2580480;
using Mode=CudaAllocationLedger::AccessMode;
void check(cudaError_t e){if(e!=cudaSuccess)throw std::runtime_error(cudaGetErrorString(e));}
struct Buffer {
 void* p=nullptr;size_t bytes=0;uint64_t id=0;uintptr_t owner=0;
 explicit Buffer(size_t n):bytes(n),owner(reinterpret_cast<uintptr_t>(this)) {
  int device=-1;if(!n||cudaGetDevice(&device)!=cudaSuccess||device!=0)throw std::invalid_argument("invalid GPU buffer device or size");check(cudaMalloc(&p,n));
  try {id=cuda_allocation_ledger().register_allocation(reinterpret_cast<uintptr_t>(p),owner,0,n,true);}catch(...){cudaFree(p);throw;}
  if(!id){cudaFree(p);throw std::runtime_error("GPU allocation registration failed");}
  try {CudaResourceUse use(cuda_allocation_ledger(),id,owner,p,0,nullptr,false,Mode::WRITE);use.submit_scoped([&](CudaScopedAccess& a){a.launch([&](void* q,cudaStream_t stream){check(cudaMemsetAsync(q,0,n,stream));});});use.complete();}
  catch(...){cuda_allocation_ledger().quarantine(id,owner,"decoder initialization failure");throw;}
 }
 Buffer(const Buffer&)=delete;Buffer& operator=(const Buffer&)=delete;
 ~Buffer(){try{if(!cuda_allocation_ledger().release(id,owner,[&]{return cudaFree(p)==cudaSuccess;}))cuda_allocation_ledger().quarantine(id,owner,"decoder allocation release not proven");}catch(...){}}
 void upload(const void* src){CudaResourceUse use(cuda_allocation_ledger(),id,owner,p,0,nullptr,false,Mode::WRITE);use.submit_scoped([&](CudaScopedAccess&a){a.launch([&](void*q,cudaStream_t){check(cudaMemcpy(q,src,bytes,cudaMemcpyHostToDevice));});});use.complete();}
 void read_part(void* dst,size_t offset,size_t count){if(offset>bytes||count>bytes-offset)throw std::out_of_range("GPU read bounds");CudaResourceUse use(cuda_allocation_ledger(),id,owner,p,0,nullptr,false,Mode::READ);use.submit_scoped([&](CudaScopedAccess&a){a.launch([&](void*q,cudaStream_t){check(cudaMemcpy(dst,static_cast<char*>(q)+offset,count,cudaMemcpyDeviceToHost));});});use.complete();}
 CudaResourceTransaction::Request request(Mode mode)const{return {id,owner,p,mode};}
};
}
struct GlmGpuDecoder::Impl {
 GgufReader reader;Buffer a{H_BYTES},b{H_BYTES},moe{moe_workspace_bytes()};ExpertCudaCache cache;std::vector<std::unique_ptr<Buffer>> attentions;size_t capacity,pos=0;mutable std::mutex mutex;bool failed=false;
 explicit Impl(const std::string& path,size_t slots,size_t cap):reader(path),cache(reader,slots,0,nullptr),capacity(cap){if(!cap||cap>2048)throw std::invalid_argument("unsupported GPU context capacity");GlmCpuModel validator(path);if(validator.layer_count()!=47||validator.manifest().size()!=844)throw std::runtime_error("unsupported checkpoint architecture");attentions.reserve(47);for(size_t i=0;i<47;i++)attentions.push_back(std::make_unique<Buffer>(mla_attention_workspace_bytes(cap)));}
 const Tensor& get(const std::string& name)const{for(const auto&t:reader.tensors())if(t.name==name)return t;throw std::runtime_error("missing tensor "+name);}
 const Tensor& tensor(const std::string& name,uint32_t type,const std::vector<uint64_t>& dims)const{const auto&t=get(name);if(t.type!=type||t.dims!=dims)throw std::runtime_error("unsupported tensor "+name);return t;}
 void layer(size_t layer,Buffer& input,Buffer& output,size_t position){
  auto& attention=*attentions[layer];
  const std::string p="blk."+std::to_string(layer)+".";std::vector<const Tensor*> ts;
  for(const char* name:{"attn_q_a.weight","attn_q_a_norm.weight","attn_q_b.weight","attn_kv_a_mqa.weight","attn_kv_a_norm.weight","attn_k_b.weight","attn_v_b.weight","attn_output.weight","attn_norm.weight","ffn_norm.weight"})ts.push_back(&get(p+name));
  const uint32_t expected[]={12,0,12,12,0,6,12,12,0,0};for(size_t i=0;i<ts.size();i++)if(ts[i]->type!=expected[i])throw std::runtime_error("unsupported attention tensor type");
  if(layer){ts.push_back(&tensor(p+"ffn_gate_inp.weight",0,{2048,64}));ts.push_back(&tensor(p+"exp_probs_b.bias",0,{64}));}
  std::vector<size_t> off;size_t bytes=0;for(auto*t:ts){bytes=(bytes+255)&~size_t(255);off.push_back(bytes);bytes+=size_t(t->bytes);}std::vector<uint8_t> host(bytes);for(size_t i=0;i<ts.size();i++)std::memcpy(host.data()+off[i],reader.data(*ts[i]),ts[i]->bytes);Buffer weights(bytes);weights.upload(host.data());std::vector<size_t> aoff(off.begin(),off.begin()+8);
  {CudaResourceTransaction tx(cuda_allocation_ledger(),0,nullptr,{weights.request(Mode::READ),input.request(Mode::READ),attention.request(Mode::WRITE),moe.request(Mode::WRITE)});tx.submit([&](CudaScopedGroupAccess& x){x.launch([&](void*const*q,cudaStream_t st){auto w=(const uint8_t*)q[0];auto in=(float*)q[1];auto at=(float*)q[2];auto m=(float*)q[3];launch_rms_norm_fp32(in,H_BYTES,(const float*)(w+off[8]),H_BYTES,H,1e-5f,at+mla_workspace_input_offset(capacity),H_BYTES,st);launch_mla_attention_component(w,bytes,aoff,at,attention.bytes,capacity,position,st);launch_layer_ffn_input(in,at+mla_workspace_output_offset(capacity),(const float*)(w+off[9]),at+mla_workspace_residual_offset(capacity),m+moe_input_offset(),st);if(layer)launch_moe_router_component(w+off[10],ts[10]->bytes+ts[11]->bytes,m,moe.bytes,st);});});tx.complete();}
  if(!layer){
   auto&g=tensor(p+"ffn_gate.weight",12,{2048,10240});auto&u=tensor(p+"ffn_up.weight",12,{2048,10240});auto&d=tensor(p+"ffn_down.weight",14,{10240,2048});size_t gb=g.bytes,ub=u.bytes,db=d.bytes;std::vector<uint8_t> data(gb+ub+db);std::memcpy(data.data(),reader.data(g),gb);std::memcpy(data.data()+gb,reader.data(u),ub);std::memcpy(data.data()+gb+ub,reader.data(d),db);Buffer dense(data.size()),scratch(2*10240*sizeof(float));dense.upload(data.data());
   CudaResourceTransaction tx(cuda_allocation_ledger(),0,nullptr,{dense.request(Mode::READ),attention.request(Mode::READ),moe.request(Mode::WRITE),scratch.request(Mode::WRITE),output.request(Mode::WRITE)});tx.submit([&](CudaScopedGroupAccess&x){x.launch([&](void*const*q,cudaStream_t st){auto w=(const uint8_t*)q[0];auto at=(float*)q[1];auto m=(float*)q[2];launch_dense_ffn(w,gb,w+gb,ub,w+gb+ub,db,m+moe_input_offset(),H_BYTES,(float*)q[3],scratch.bytes,m+moe_output_offset(),H_BYTES,st);launch_layer_residual(at+mla_workspace_residual_offset(capacity),m+moe_output_offset(),(float*)q[4],st);});});tx.complete();return;
  }
  float route[4];moe.read_part(route,moe_ids_offset()*sizeof(float),sizeof(route));int ids[4];for(size_t i=0;i<4;i++){if(!std::isfinite(route[i])||route[i]<0||route[i]>=64||route[i]!=std::floor(route[i]))throw std::runtime_error("invalid GPU expert selection");ids[i]=int(route[i]);}
  auto&shared_gate=tensor(p+"ffn_gate_shexp.weight",12,{2048,1536});auto&shared_up=tensor(p+"ffn_up_shexp.weight",12,{2048,1536});auto&down=get(p+"ffn_down_exps.weight");auto&shared_down=get(p+"ffn_down_shexp.weight");if((down.type!=12&&down.type!=14)||shared_down.type!=down.type||down.dims!=std::vector<uint64_t>{1536,2048,64}||shared_down.dims!=std::vector<uint64_t>{1536,2048})throw std::runtime_error("unsupported expert down tensor");size_t ds=down.type==12?DS_Q4:DS_Q6;if(shared_gate.bytes!=GS||shared_up.bytes!=US||shared_down.bytes!=ds)throw std::runtime_error("invalid shared expert length");std::vector<uint8_t> packed(GS+US+ds);std::memcpy(packed.data(),reader.data(shared_gate),GS);std::memcpy(packed.data()+GS,reader.data(shared_up),US);std::memcpy(packed.data()+GS+US,reader.data(shared_down),ds);Buffer shared(packed.size());shared.upload(packed.data());
  for(size_t i=0;i<4;i++)cache.with_expert_group(layer,ids[i],{moe.request(Mode::WRITE)},[&](void*const*q,cudaStream_t st){launch_moe_single_expert_typed((const uint8_t*)q[0],GS+US+ds,down.type,(float*)q[1],moe.bytes,i,st);});
  {CudaResourceTransaction tx(cuda_allocation_ledger(),0,nullptr,{shared.request(Mode::READ),attention.request(Mode::READ),moe.request(Mode::WRITE),output.request(Mode::WRITE)});tx.submit([&](CudaScopedGroupAccess&x){x.launch([&](void*const*q,cudaStream_t st){auto at=(float*)q[1];auto m=(float*)q[2];launch_moe_single_expert_typed((const uint8_t*)q[0],shared.bytes,down.type,m,moe.bytes,4,st);launch_moe_aggregate_component(m,moe.bytes,st);launch_layer_residual(at+mla_workspace_residual_offset(capacity),m+moe_output_offset(),(float*)q[3],st);});});tx.complete();}
 }
 void copy(const GpuTensorBuffer& src,const GpuTensorBuffer& dst){
  auto&ledger=cuda_allocation_ledger();if(src.id==dst.id||src.bytes<H_BYTES||dst.bytes<H_BYTES||!ledger.allocation_covers(src.id,src.owner,reinterpret_cast<uintptr_t>(src.pointer),0,H_BYTES)||!ledger.allocation_covers(dst.id,dst.owner,reinterpret_cast<uintptr_t>(dst.pointer),0,H_BYTES))throw std::invalid_argument("invalid GPU tensor buffer");
  CudaResourceTransaction tx(ledger,0,nullptr,{{src.id,src.owner,src.pointer,Mode::READ},{dst.id,dst.owner,dst.pointer,Mode::WRITE}});tx.submit([&](CudaScopedGroupAccess&x){x.launch([&](void*const*q,cudaStream_t st){check(cudaMemcpyAsync(q[1],q[0],H_BYTES,cudaMemcpyDeviceToDevice,st));});});tx.complete();
 }
 GpuTensorBuffer view(Buffer& x){return {x.id,x.owner,x.p,x.bytes};}
 void execute(const GpuTensorBuffer& input,const GpuTensorBuffer& output,size_t position){copy(input,view(a));Buffer* in=&a;Buffer* out=&b;for(size_t i=0;i<47;i++){layer(i,*in,*out,position);std::swap(in,out);}copy(view(*in),output);}
 void forward(const GpuTensorBuffer& input,const GpuTensorBuffer& output){std::lock_guard<std::mutex> lock(mutex);if(failed)throw std::runtime_error("GPU decoder quarantined after failure");if(pos)throw std::logic_error("reset cached decoder before stateless forward");try{execute(input,output,0);}catch(...){failed=true;throw;}}
 void forward_next(const GpuTensorBuffer& input,const GpuTensorBuffer& output){std::lock_guard<std::mutex> lock(mutex);if(failed)throw std::runtime_error("GPU decoder quarantined after failure");if(pos>=capacity)throw std::out_of_range("GPU decoder context exhausted");try{execute(input,output,pos);++pos;}catch(...){failed=true;throw;}}
 void reset(){std::lock_guard<std::mutex> lock(mutex);if(failed)throw std::runtime_error("GPU decoder quarantined after failure");pos=0;}
 size_t position()const{std::lock_guard<std::mutex> lock(mutex);return pos;}
};
GlmGpuDecoder::GlmGpuDecoder(const std::string& path,size_t slots,size_t capacity):impl_(std::make_unique<Impl>(path,slots,capacity)){}
GlmGpuDecoder::~GlmGpuDecoder()=default;
void GlmGpuDecoder::forward(const GpuTensorBuffer& input,const GpuTensorBuffer& output){impl_->forward(input,output);}
void GlmGpuDecoder::forward_next(const GpuTensorBuffer& input,const GpuTensorBuffer& output){impl_->forward_next(input,output);}
size_t GlmGpuDecoder::position()const{return impl_->position();}
size_t GlmGpuDecoder::kv_bytes()const{return 47*impl_->capacity*(512+64)*sizeof(float);}
void GlmGpuDecoder::reset(){impl_->reset();}
}
