#include "../../src/runtime/model/glm47/quant_cuda.h"
#include "../../src/runtime/model/glm47/gguf_reader.h"
#include "../../src/runtime/model/glm47/cpu_backend.h"
#include "../../src/runtime/model/glm47/q4k.h"
#include "../../backend/platform/cuda/cuda_resource_use.cuh"
#include <cuda_runtime.h>
#include <algorithm>
#include <cmath>
#include <cstring>
#include <iostream>
#include <stdexcept>
#include <vector>
using namespace neurx::glm47;
static void check(cudaError_t e){if(e!=cudaSuccess)throw std::runtime_error(cudaGetErrorString(e));}
struct Buffer{void*p=nullptr;size_t bytes;uint64_t id;uintptr_t owner;
 explicit Buffer(size_t n):bytes(n),owner(reinterpret_cast<uintptr_t>(this)){check(cudaMalloc(&p,n));id=cuda_allocation_ledger().register_allocation(reinterpret_cast<uintptr_t>(p),owner,0,n,true);if(!id){cudaFree(p);throw std::runtime_error("register");}CudaResourceUse u(cuda_allocation_ledger(),id,owner,p,0,nullptr,false,CudaAllocationLedger::AccessMode::WRITE);u.submit_scoped([&](CudaScopedAccess&a){a.launch([&](void*q,cudaStream_t s){check(cudaMemsetAsync(q,0,n,s));});});u.complete();}
 ~Buffer(){try{if(!cuda_allocation_ledger().release(id,owner,[&]{return cudaFree(p)==cudaSuccess;}))cuda_allocation_ledger().quarantine(id,owner,"chain cleanup");}catch(...){}}
 void upload(const void* src){CudaResourceUse u(cuda_allocation_ledger(),id,owner,p,0,nullptr,false,CudaAllocationLedger::AccessMode::WRITE);u.submit_scoped([&](CudaScopedAccess&a){a.copy_from_host(0,src,bytes);});u.complete();}
 void read(void* dst){CudaResourceUse u(cuda_allocation_ledger(),id,owner,p,0,nullptr,false,CudaAllocationLedger::AccessMode::READ);u.submit_scoped([&](CudaScopedAccess&a){a.launch([&](void*q,cudaStream_t s){check(cudaMemcpyAsync(dst,q,bytes,cudaMemcpyDeviceToHost,s));});});u.complete();}
};
int main(int argc,char**argv){try{if(argc!=2)return 2;check(cudaSetDevice(0));GgufReader g(argv[1]);auto get=[&](const char*n)->const Tensor&{auto i=std::find_if(g.tensors().begin(),g.tensors().end(),[&](const Tensor&t){return t.name==n;});if(i==g.tensors().end())throw std::runtime_error("missing tensor");return *i;};const auto&emb=get("token_embd.weight");const auto&norm=get("blk.0.attn_norm.weight");const auto&q=get("blk.0.attn_q_a.weight");if(emb.type!=12||norm.type!=0||q.type!=12||q.dims[0]!=2048||q.dims[1]!=768)throw std::runtime_error("unexpected layout");
 const size_t rowbytes=2048/256*144;const size_t token_id=154822;const uint8_t* row=g.data(emb)+token_id*rowbytes;std::vector<float> ref_emb(2048),ref_norm(2048),ref_q(768),actual_emb(2048),actual_norm(2048),actual_q(768),weights(2048);std::memcpy(weights.data(),g.data(norm),weights.size()*sizeof(float));for(size_t i=0;i<8;i++)decode_q4_k(row+i*144,ref_emb.data()+i*256);rms_norm(ref_emb.data(),weights.data(),ref_norm.data(),2048,1e-5f);quant_matvec(12,g.data(q),q.bytes,768,2048,ref_norm.data(),ref_q.data());
 Buffer w(rowbytes),n(2048*sizeof(float)),mat(q.bytes),x(2048*sizeof(float)),y(2048*sizeof(float)),z(768*sizeof(float));w.upload(row);n.upload(weights.data());mat.upload(g.data(q));using M=CudaAllocationLedger::AccessMode;
 CudaResourceTransaction tx(cuda_allocation_ledger(),0,nullptr,{{w.id,w.owner,w.p,M::READ},{n.id,n.owner,n.p,M::READ},{mat.id,mat.owner,mat.p,M::READ},{x.id,x.owner,x.p,M::WRITE},{y.id,y.owner,y.p,M::WRITE},{z.id,z.owner,z.p,M::WRITE}});
 tx.submit([&](CudaScopedGroupAccess&a){a.launch([&](void*const*p,cudaStream_t s){launch_quant_dequant(12,(const uint8_t*)p[0],rowbytes,2048,(float*)p[3],2048*sizeof(float),s);launch_rms_norm_fp32((const float*)p[3],2048*sizeof(float),(const float*)p[1],2048*sizeof(float),2048,1e-5f,(float*)p[4],2048*sizeof(float),s);launch_quant_matmul(12,(const uint8_t*)p[2],q.bytes,768,2048,(const float*)p[4],1,2048*sizeof(float),(float*)p[5],768*sizeof(float),s);});});tx.complete();x.read(actual_emb.data());y.read(actual_norm.data());z.read(actual_q.data());
 auto compare=[](const auto&a,const auto&b,float tol){float max=0;for(size_t i=0;i<a.size();i++){if(!std::isfinite(b[i]))throw std::runtime_error("nonfinite");float e=std::fabs(a[i]-b[i]);max=std::max(max,e);if(e>tol+tol*std::fabs(a[i]))throw std::runtime_error("chain numerical mismatch");}return max;};std::cout<<"PASS acceptance prompt token 154822 -> GPU embedding decode -> FP32 RMSNorm -> Q4_K query projection; max_errors="<<compare(ref_emb,actual_emb,1e-6f)<<","<<compare(ref_norm,actual_norm,1e-5f)<<","<<compare(ref_q,actual_q,1e-4f)<<"\n";
 }catch(const std::exception&e){std::cerr<<"FAIL "<<e.what()<<'\n';return 1;}}
