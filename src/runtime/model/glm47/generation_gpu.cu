#include "generation_gpu.h"
#include "decoder_gpu.h"
#include "output_head_gpu.h"
#include "quant_cuda.h"
#include "../../../../backend/platform/cuda/cuda_resource_use.cuh"
#include <cuda_runtime.h>
#include <chrono>
#include <stdexcept>
#include <vector>
namespace neurx::glm47 {
namespace {
using Mode=CudaAllocationLedger::AccessMode;
void check(cudaError_t e){if(e!=cudaSuccess)throw std::runtime_error(cudaGetErrorString(e));}
struct Buffer {
 void* p=nullptr;size_t bytes;uint64_t id=0;uintptr_t owner;
 explicit Buffer(size_t n):bytes(n),owner(reinterpret_cast<uintptr_t>(this)){
  int device=-1;if(!n||cudaGetDevice(&device)!=cudaSuccess||device!=0)throw std::invalid_argument("invalid generation GPU device");check(cudaMalloc(&p,n));
  try{id=cuda_allocation_ledger().register_allocation(reinterpret_cast<uintptr_t>(p),owner,0,n,true);}catch(...){cudaFree(p);throw;}
  if(!id){cudaFree(p);throw std::runtime_error("generation allocation registration failed");}
  try{CudaResourceUse u(cuda_allocation_ledger(),id,owner,p,0,nullptr,false,Mode::WRITE);u.submit_scoped([&](CudaScopedAccess&a){a.launch([&](void*q,cudaStream_t st){check(cudaMemsetAsync(q,0,n,st));});});u.complete();}catch(...){cuda_allocation_ledger().quarantine(id,owner,"generation initialization failure");throw;}
 }
 ~Buffer(){try{if(!cuda_allocation_ledger().release(id,owner,[&]{return cudaFree(p)==cudaSuccess;}))cuda_allocation_ledger().quarantine(id,owner,"generation cleanup not proven");}catch(...){}}
 Buffer(const Buffer&)=delete;Buffer& operator=(const Buffer&)=delete;
 void upload(const void* src){CudaResourceUse u(cuda_allocation_ledger(),id,owner,p,0,nullptr,false,Mode::WRITE);u.submit_scoped([&](CudaScopedAccess&a){a.launch([&](void*q,cudaStream_t){check(cudaMemcpy(q,src,bytes,cudaMemcpyHostToDevice));});});u.complete();}
 void read(void* dst){CudaResourceUse u(cuda_allocation_ledger(),id,owner,p,0,nullptr,false,Mode::READ);u.submit_scoped([&](CudaScopedAccess&a){a.launch([&](void*q,cudaStream_t){check(cudaMemcpy(dst,q,bytes,cudaMemcpyDeviceToHost));});});u.complete();}
 GpuTensorBuffer view(){return {id,owner,p,bytes};}
};
}
GenerationResult generate_gpu(const std::string& path,const std::vector<ChatMessage>& messages,const GenerationOptions& opts,const GenerationProgress& progress){
 constexpr size_t H=2048,V=154880,PER_POSITION=47*576*sizeof(float);if(messages.empty()||!opts.max_tokens||opts.max_tokens>4096)throw std::invalid_argument("invalid GPU generation request");validate_sampling_config(opts.sampling);if(opts.sampling.temperature!=0||opts.sampling.repetition_penalty!=1||opts.sampling.frequency_penalty!=0)throw std::invalid_argument("GPU generation currently supports unpenalized greedy sampling only");
 GgufReader r(path);GlmTokenizer tok(r);if(tok.vocab_size()!=V)throw std::invalid_argument("unsupported GPU vocabulary");GenerationResult result;auto t0=std::chrono::steady_clock::now();result.prompt=render_chat(messages,true,opts.enable_thinking);result.prompt_ids=tok.encode(result.prompt);result.tokenize_ms=std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-t0).count();if(result.prompt_ids.empty()||opts.max_tokens>2048||result.prompt_ids.size()>2048-opts.max_tokens)throw std::invalid_argument("GPU context capacity exceeded");size_t capacity=result.prompt_ids.size()+opts.max_tokens;if(capacity>opts.kv_budget_bytes/PER_POSITION)throw std::invalid_argument("GPU KV budget exceeded");
 const Tensor* emb=nullptr;for(const auto&t:r.tensors())if(t.name=="token_embd.weight")emb=&t;if(!emb||emb->type!=12||emb->dims!=std::vector<uint64_t>{H,V})throw std::invalid_argument("unsupported embedding tensor");std::vector<uint8_t> allowed(V,1);for(size_t i=0;i<V;i++)if(tok.is_unused(i)||(tok.is_control(i)&&!glm_gpu_is_stop_token(i)))allowed[i]=0;
 Buffer embedding(1152),input(H*4),hidden(H*4),mask(V),logits(V*4),selected(sizeof(uint32_t));mask.upload(allowed.data());GlmGpuDecoder decoder(path,8,capacity);GlmGpuOutputHead head(path);result.kv_bytes=decoder.kv_bytes();
 auto step=[&](int32_t token){if(token<0||size_t(token)>=V)throw std::invalid_argument("token out of range");embedding.upload(r.data(*emb)+size_t(token)*1152);CudaResourceTransaction tx(cuda_allocation_ledger(),0,nullptr,{{embedding.id,embedding.owner,embedding.p,Mode::READ},{input.id,input.owner,input.p,Mode::WRITE}});tx.submit([&](CudaScopedGroupAccess&a){a.launch([&](void*const*p,cudaStream_t st){launch_quant_dequant(12,(const uint8_t*)p[0],1152,H,(float*)p[1],H*4,st);});});tx.complete();decoder.forward_next(input.view(),hidden.view());};
 for(size_t i=0;i<result.prompt_ids.size();i++){auto t=std::chrono::steady_clock::now();step(result.prompt_ids[i]);double ms=std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-t).count();result.prefill_ms.push_back(ms);if(progress)progress("prefill",i,result.prompt_ids[i],ms);}
 for(size_t i=0;i<opts.max_tokens;i++){head.forward(hidden.view(),mask.view(),logits.view(),selected.view());uint32_t id=UINT32_MAX;selected.read(&id);if(id>=V)throw std::runtime_error("GPU logits invalid or no token allowed");result.generated_ids.push_back(int32_t(id));if(progress)progress("sample",i,id,0);if(glm_gpu_is_stop_token(id)){result.stop_reason="eos";break;}if(i+1==opts.max_tokens){result.stop_reason="max_tokens";break;}auto t=std::chrono::steady_clock::now();step(id);double ms=std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-t).count();result.decode_ms.push_back(ms);if(progress)progress("decode",i,id,ms);}
 result.text=tok.decode(result.generated_ids,true);return result;
}
}
