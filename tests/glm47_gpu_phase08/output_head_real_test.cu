#include "../../src/runtime/model/glm47/output_head_gpu.h"
#include "../../src/runtime/model/glm47/decoder_gpu.h"
#include "../../src/runtime/model/glm47/gguf_reader.h"
#include "../../src/runtime/model/glm47/model_cpu.h"
#include "../../src/runtime/model/glm47/tokenizer.h"
#include "../../src/runtime/model/glm47/sampling.h"
#include "../../src/runtime/model/glm47/quant_cuda.h"
#include "../../backend/platform/cuda/cuda_resource_use.cuh"
#include <cuda_runtime.h>
#include <algorithm>
#include <cmath>
#include <cstring>
#include <iostream>
#include <stdexcept>
#include <vector>
using namespace neurx::glm47;
void check(cudaError_t e){if(e!=cudaSuccess)throw std::runtime_error(cudaGetErrorString(e));}
struct Buffer{void*p=nullptr;size_t bytes;uint64_t id;uintptr_t owner;explicit Buffer(size_t n):bytes(n),owner(reinterpret_cast<uintptr_t>(this)){check(cudaMalloc(&p,n));id=cuda_allocation_ledger().register_allocation(reinterpret_cast<uintptr_t>(p),owner,0,n,true);if(!id){cudaFree(p);throw std::runtime_error("register");}CudaResourceUse u(cuda_allocation_ledger(),id,owner,p,0,nullptr,false,CudaAllocationLedger::AccessMode::WRITE);u.submit_scoped([&](CudaScopedAccess&a){a.launch([&](void*q,cudaStream_t s){check(cudaMemsetAsync(q,0,n,s));});});u.complete();}~Buffer(){try{if(!cuda_allocation_ledger().release(id,owner,[&]{return cudaFree(p)==cudaSuccess;}))cuda_allocation_ledger().quarantine(id,owner,"output test cleanup");}catch(...){}}void upload(const void*src){CudaResourceUse u(cuda_allocation_ledger(),id,owner,p,0,nullptr,false,CudaAllocationLedger::AccessMode::WRITE);u.submit_scoped([&](CudaScopedAccess&a){a.launch([&](void*q,cudaStream_t){check(cudaMemcpy(q,src,bytes,cudaMemcpyHostToDevice));});});u.complete();}void read(void*dst){CudaResourceUse u(cuda_allocation_ledger(),id,owner,p,0,nullptr,false,CudaAllocationLedger::AccessMode::READ);u.submit_scoped([&](CudaScopedAccess&a){a.launch([&](void*q,cudaStream_t){check(cudaMemcpy(dst,q,bytes,cudaMemcpyDeviceToHost));});});u.complete();}GpuTensorBuffer view(){return {id,owner,p,bytes};}};
int main(int argc,char**argv){try{
 if(argc!=2)return 2;check(cudaSetDevice(0));check(cudaFree(nullptr));constexpr size_t H=2048,V=154880;if(!glm_gpu_is_stop_token(154820)||!glm_gpu_is_stop_token(154827)||!glm_gpu_is_stop_token(154829)||glm_gpu_is_stop_token(1208))throw std::runtime_error("stop token classification");GgufReader r(argv[1]);GlmTokenizer tok(r);if(tok.vocab_size()!=V)throw std::runtime_error("vocabulary mismatch");std::vector<uint8_t> allowed(V,1);for(size_t i=0;i<V;i++)if(tok.is_unused(i)||(tok.is_control(i)&&i!=154820&&i!=154827&&i!=154829))allowed[i]=0;
 GlmCpuModel cpu(argv[1]);auto session=cpu.create_session(1);ModelTrace trace;auto expected=session->forward(154822,&trace);Sampler sampler(0);int32_t expected_id=sampler.select(expected,{},allowed,SamplingConfig{});
 const Tensor* emb=nullptr;for(auto&t:r.tensors())if(t.name=="token_embd.weight")emb=&t;if(!emb||emb->type!=12||emb->dims!=std::vector<uint64_t>{H,V})throw std::runtime_error("embedding");const auto* row=r.data(*emb)+154822*1152;
 Buffer embedding(1152),input(H*4),hidden(H*4),mask(V),logits(V*4),selected(sizeof(uint32_t));embedding.upload(row);mask.upload(allowed.data());using M=CudaAllocationLedger::AccessMode;
 {CudaResourceTransaction tx(cuda_allocation_ledger(),0,nullptr,{{embedding.id,embedding.owner,embedding.p,M::READ},{input.id,input.owner,input.p,M::WRITE}});tx.submit([&](CudaScopedGroupAccess&a){a.launch([&](void*const*p,cudaStream_t st){launch_quant_dequant(12,(const uint8_t*)p[0],1152,H,(float*)p[1],H*4,st);});});tx.complete();}
 GlmGpuDecoder decoder(argv[1]);decoder.forward(input.view(),hidden.view());GlmGpuOutputHead head(argv[1]);head.forward(hidden.view(),mask.view(),logits.view(),selected.view());std::vector<float> got(V);uint32_t id=UINT32_MAX;logits.read(got.data());selected.read(&id);double max=0,mean=0,sum=0,den=0;for(size_t i=0;i<V;i++){double e=std::abs(double(got[i])-expected[i]);if(!std::isfinite(got[i])||e>0.0008+0.0008*std::abs(expected[i]))throw std::runtime_error("logits mismatch at "+std::to_string(i)+" err="+std::to_string(e));max=std::max(max,e);mean+=e;sum+=e*e;den+=double(expected[i])*expected[i];}if(id!=uint32_t(expected_id))throw std::runtime_error("greedy mismatch");std::cout<<"PASS real decoder -> GPU final norm -> Q6_K logits -> masked GPU greedy vocab="<<V<<" token="<<id<<" max_abs="<<max<<" mean_abs="<<mean/V<<" rel_l2="<<std::sqrt(sum/(den+1e-30))<<"\n";
 std::fill(allowed.begin(),allowed.end(),0);mask.upload(allowed.data());head.forward(hidden.view(),mask.view(),logits.view(),selected.view());selected.read(&id);if(id!=UINT32_MAX)throw std::runtime_error("empty mask accepted");std::cout<<"PASS empty allowed mask returns explicit sentinel\n";
 }catch(const std::exception&e){std::cerr<<"FAIL "<<e.what()<<"\n";return 1;}}
