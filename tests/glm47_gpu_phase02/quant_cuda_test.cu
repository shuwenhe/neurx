#include "../../src/runtime/model/glm47/quant_cuda.h"
#include "../../src/runtime/model/glm47/gguf_reader.h"
#include "../../src/runtime/model/glm47/cpu_backend.h"
#include "../../src/runtime/model/glm47/q4k.h"
#include "../../backend/platform/cuda/cuda_resource_use.cuh"
#include <cuda_runtime.h>
#include <algorithm>
#include <cmath>
#include <iostream>
#include <stdexcept>
#include <string>
#include <vector>
using namespace neurx::glm47;
static void check(cudaError_t e){if(e!=cudaSuccess)throw std::runtime_error(cudaGetErrorString(e));}
struct Buffer {
 void* p=nullptr; size_t bytes; CudaAllocationLedger::Id id=0; uintptr_t owner;
 explicit Buffer(size_t n):bytes(n),owner(reinterpret_cast<uintptr_t>(this)) {
  check(cudaMalloc(&p,n));
  id=cuda_allocation_ledger().register_allocation(reinterpret_cast<uintptr_t>(p),owner,0,n,true);
  if(!id){cudaFree(p);p=nullptr;throw std::runtime_error("ledger registration failed");}
  CudaResourceUse init(cuda_allocation_ledger(),id,owner,p,0,nullptr,false,CudaAllocationLedger::AccessMode::WRITE);
  init.submit_scoped([&](CudaScopedAccess& a){a.launch([&](void* q,cudaStream_t s){check(cudaMemsetAsync(q,0,n,s));});});init.complete();
 }
 ~Buffer(){if(!p)return;try{if(!cuda_allocation_ledger().release(id,owner,[&]{return cudaFree(p)==cudaSuccess;}))cuda_allocation_ledger().quarantine(id,owner,"test release not proven");}catch(...){}}
 void upload(const void* src){CudaResourceUse u(cuda_allocation_ledger(),id,owner,p,0,nullptr,false,CudaAllocationLedger::AccessMode::WRITE);u.submit_scoped([&](CudaScopedAccess&a){a.copy_from_host(0,src,bytes);});u.complete();}
 void download(void* dst){CudaResourceUse u(cuda_allocation_ledger(),id,owner,p,0,nullptr,false,CudaAllocationLedger::AccessMode::READ);u.submit_scoped([&](CudaScopedAccess&a){a.launch([&](void* q,cudaStream_t s){check(cudaMemcpyAsync(dst,q,bytes,cudaMemcpyDeviceToHost,s));});});u.complete();}
};
int main(int argc,char**argv){try{
 if(argc!=2)return 2;check(cudaSetDevice(0));GgufReader gg(argv[1]);
 for(auto name:{"blk.0.attn_q_a.weight","blk.1.ffn_down_exps.weight","blk.0.attn_k_b.weight"}){
  auto it=std::find_if(gg.tensors().begin(),gg.tensors().end(),[&](const Tensor&t){return t.name==name;});if(it==gg.tensors().end())throw std::runtime_error("missing tensor");
  size_t cols=it->dims[0],rows=size_t(it->dims[1]),batch=3,block=it->type==6?32:256,stride=it->type==6?22:it->type==12?144:210;
  size_t bytes=rows*cols/block*stride;const uint8_t* weights=gg.data(*it);std::vector<float> x(cols*batch),ref(rows*batch),got(rows*batch),decoded(rows*cols),dref(rows*cols);
  for(size_t i=0;i<x.size();i++)x[i]=float(int(i%31)-15)/17.f;
  quant_matmul(it->type,weights,bytes,rows,cols,x.data(),batch,ref.data());
  for(size_t i=0;i<rows*cols;i+=block){auto p=weights+i/block*stride;if(it->type==6)decode_q5_0(p,dref.data()+i);else if(it->type==12)decode_q4_k(p,dref.data()+i);else decode_q6_k(p,dref.data()+i);}
  Buffer w(bytes),dx(x.size()*sizeof(float)),dy(got.size()*sizeof(float)),dd(decoded.size()*sizeof(float));w.upload(weights);dx.upload(x.data());
  bool rejected=false;
  try { launch_quant_dequant(it->type,(const uint8_t*)w.p,bytes,rows*cols,(float*)dd.p,decoded.size()*sizeof(float)-1,nullptr); } catch(const std::invalid_argument&) { rejected=true; }
  if(!rejected)throw std::runtime_error("short output not rejected");
  rejected=false;
  try { launch_quant_matmul(it->type,(const uint8_t*)w.p,bytes-1,rows,cols,(const float*)dx.p,batch,x.size()*sizeof(float),(float*)dy.p,got.size()*sizeof(float),nullptr); } catch(const std::invalid_argument&) { rejected=true; }
  if(!rejected)throw std::runtime_error("short weights not rejected");
  rejected=false;
  try { launch_quant_matmul(it->type,(const uint8_t*)w.p,bytes,rows,cols,(const float*)dx.p,batch,x.size()*sizeof(float)-1,(float*)dy.p,got.size()*sizeof(float),nullptr); } catch(const std::invalid_argument&) { rejected=true; }
  if(!rejected)throw std::runtime_error("short input not rejected");
  rejected=false;
  try { launch_quant_matmul(it->type,(const uint8_t*)w.p,bytes,rows,cols,(const float*)dx.p,batch,x.size()*sizeof(float),(float*)dy.p,got.size()*sizeof(float)-1,nullptr); } catch(const std::invalid_argument&) { rejected=true; }
  if(!rejected)throw std::runtime_error("short matmul output not rejected");
  using Mode=CudaAllocationLedger::AccessMode;
  cudaEvent_t ds,de,ms,me;check(cudaEventCreate(&ds));check(cudaEventCreate(&de));check(cudaEventCreate(&ms));check(cudaEventCreate(&me));
  CudaResourceTransaction tx(cuda_allocation_ledger(),0,nullptr,{{w.id,w.owner,w.p,Mode::READ},{dx.id,dx.owner,dx.p,Mode::READ},{dy.id,dy.owner,dy.p,Mode::WRITE},{dd.id,dd.owner,dd.p,Mode::WRITE}});
  tx.submit([&](CudaScopedGroupAccess&a){a.launch([&](void*const*p,cudaStream_t s){check(cudaEventRecord(ds,s));launch_quant_dequant(it->type,(const uint8_t*)p[0],bytes,rows*cols,(float*)p[3],decoded.size()*sizeof(float),s);check(cudaEventRecord(de,s));check(cudaEventRecord(ms,s));launch_quant_matmul(it->type,(const uint8_t*)p[0],bytes,rows,cols,(const float*)p[1],batch,x.size()*sizeof(float),(float*)p[2],got.size()*sizeof(float),s);check(cudaEventRecord(me,s));});});tx.complete();float dequant_ms=0,matmul_ms=0;check(cudaEventElapsedTime(&dequant_ms,ds,de));check(cudaEventElapsedTime(&matmul_ms,ms,me));check(cudaEventDestroy(ds));check(cudaEventDestroy(de));check(cudaEventDestroy(ms));check(cudaEventDestroy(me));dy.download(got.data());dd.download(decoded.data());
  float max_deq=0,max_mul=0;for(size_t i=0;i<decoded.size();i++){if(!std::isfinite(decoded[i]))throw std::runtime_error("nonfinite dequant");max_deq=std::max(max_deq,std::fabs(decoded[i]-dref[i]));if(std::fabs(decoded[i]-dref[i])>1e-6f+1e-6f*std::fabs(dref[i]))throw std::runtime_error("dequant mismatch");}
  for(size_t i=0;i<got.size();i++){if(!std::isfinite(got[i]))throw std::runtime_error("nonfinite matmul");max_mul=std::max(max_mul,std::fabs(got[i]-ref[i]));if(std::fabs(got[i]-ref[i])>2e-4f+2e-4f*std::fabs(ref[i]))throw std::runtime_error("matmul mismatch");}
  std::cout<<"PASS "<<name<<" type="<<it->type<<" rows="<<rows<<" cols="<<cols<<" batch="<<batch<<" max_dequant_error="<<max_deq<<" max_matmul_error="<<max_mul<<" dequant_ms="<<dequant_ms<<" matmul_ms="<<matmul_ms<<"\n";
 }
 }catch(const std::exception&e){std::cerr<<"FAIL "<<e.what()<<'\n';return 1;}}
