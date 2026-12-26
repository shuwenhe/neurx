#include "../../src/runtime/model/glm47/mla_attention_cuda.h"
#include "../../src/runtime/model/glm47/mla_cpu.h"
#include "../../src/runtime/model/glm47/cpu_backend.h"
#include "../../src/runtime/model/glm47/gguf_reader.h"
#include "../../backend/platform/cuda/cuda_resource_use.cuh"
#include <cuda_runtime.h>
#include <algorithm>
#include <cmath>
#include <cstring>
#include <iostream>
#include <stdexcept>
#include <string>
#include <vector>
using namespace neurx::glm47;
static void check(cudaError_t e){if(e!=cudaSuccess)throw std::runtime_error(cudaGetErrorString(e));}
struct Buffer{void*p=nullptr;size_t bytes;uint64_t id;uintptr_t owner;
 explicit Buffer(size_t n):bytes(n),owner(reinterpret_cast<uintptr_t>(this)){check(cudaMalloc(&p,n));id=cuda_allocation_ledger().register_allocation(reinterpret_cast<uintptr_t>(p),owner,0,n,true);if(!id){cudaFree(p);throw std::runtime_error("register");}CudaResourceUse u(cuda_allocation_ledger(),id,owner,p,0,nullptr,false,CudaAllocationLedger::AccessMode::WRITE);u.submit_scoped([&](CudaScopedAccess&a){a.launch([&](void*q,cudaStream_t s){check(cudaMemsetAsync(q,0,n,s));});});u.complete();}
 ~Buffer(){try{if(!cuda_allocation_ledger().release(id,owner,[&]{return cudaFree(p)==cudaSuccess;}))cuda_allocation_ledger().quarantine(id,owner,"MLA component cleanup");}catch(...){}}
 void upload(const void* src){CudaResourceUse u(cuda_allocation_ledger(),id,owner,p,0,nullptr,false,CudaAllocationLedger::AccessMode::WRITE);u.submit_scoped([&](CudaScopedAccess&a){a.copy_from_host(0,src,bytes);});u.complete();}
 void read(void* dst){CudaResourceUse u(cuda_allocation_ledger(),id,owner,p,0,nullptr,false,CudaAllocationLedger::AccessMode::READ);u.submit_scoped([&](CudaScopedAccess&a){a.launch([&](void*q,cudaStream_t s){check(cudaMemcpyAsync(dst,q,bytes,cudaMemcpyDeviceToHost,s));});});u.complete();}
};
int main(int argc,char**argv){try{
 if(argc!=2)return 2;check(cudaSetDevice(0));GgufReader r(argv[1]);auto get=[&](std::string name)->const Tensor&{for(const auto&t:r.tensors())if(t.name==name)return t;throw std::runtime_error("missing "+name);};
 std::string prefix="blk.1.";auto mat=[&](const char* name,size_t rows,size_t cols,size_t count){auto&t=get(prefix+name);std::vector<uint64_t>d{cols,rows};if(count>1)d.push_back(count);if(t.dims!=d)throw std::runtime_error("shape mismatch");return MatrixView{r.data(t),size_t(t.bytes),t.type,rows,cols,count};};
 auto norm=[&](const char*name,size_t n){auto&t=get(prefix+name);if(t.type!=0||t.dims!=std::vector<uint64_t>{n})throw std::runtime_error("norm mismatch");std::vector<float>v(n);std::memcpy(v.data(),r.data(t),n*sizeof(float));return v;};
 auto qn=norm("attn_q_a_norm.weight",768),kn=norm("attn_kv_a_norm.weight",512);
 MlaWeights cpu{mat("attn_q_a.weight",768,2048,1),qn.data(),qn.size(),mat("attn_q_b.weight",5120,768,1),mat("attn_kv_a_mqa.weight",576,2048,1),kn.data(),kn.size(),mat("attn_k_b.weight",512,192,20),mat("attn_v_b.weight",256,512,20),mat("attn_output.weight",2048,5120,1)};
 MlaConfig cfg{2048,20,768,512,192,64,256,202752,1000000.,1e-6f,1.f/16.f};MlaCache cc(1,2,512,64);
 std::vector<const Tensor*> tensors;for(const char*n:{"attn_q_a.weight","attn_q_a_norm.weight","attn_q_b.weight","attn_kv_a_mqa.weight","attn_kv_a_norm.weight","attn_k_b.weight","attn_v_b.weight","attn_output.weight"})tensors.push_back(&get(prefix+n));
 const uint32_t types[]={12,0,12,12,0,6,12,12};for(size_t i=0;i<tensors.size();i++)if(tensors[i]->type!=types[i])throw std::runtime_error("unsupported MLA tensor type");
 std::vector<size_t> offsets;size_t total=0;for(auto*t:tensors){total=(total+255)&~size_t(255);offsets.push_back(total);total+=t->bytes;}std::vector<uint8_t> host(total);for(size_t i=0;i<tensors.size();i++)std::memcpy(host.data()+offsets[i],r.data(*tensors[i]),tensors[i]->bytes);
 Buffer weights(total),workspace(mla_attention_workspace_bytes(2));weights.upload(host.data());std::vector<float> input(2048),out(2048),gpuout(2048);std::vector<float> data(workspace.bytes/sizeof(float));
 std::vector<float> prior;
 for(size_t pos=0;pos<2;pos++){
  for(size_t i=0;i<input.size();i++)input[i]=float(int((i*13+pos*7)%97)-48)/97.f;
  MlaTrace trace;mla_step(cfg,cpu,1,input.data(),pos,cc,out.data(),&trace);
  std::vector<float> qa(768),qnorm(768),kv(576),absorbed(20*512),weighted(20*512),values(20*256),residual(2048);
  quant_matvec(cpu.q_a.type,cpu.q_a.data,cpu.q_a.bytes,768,2048,input.data(),qa.data());rms_norm(qa.data(),qn.data(),qnorm.data(),768,1e-6f);
  quant_matvec(cpu.kv_a.type,cpu.kv_a.data,cpu.kv_a.bytes,576,2048,input.data(),kv.data());
  for(size_t h=0;h<20;h++){
   size_t kb=cpu.k_b.bytes/20,vb=cpu.v_b.bytes/20;
   quant_matvec(cpu.k_b.type,cpu.k_b.data+h*kb,kb,512,192,trace.query.data()+h*256,absorbed.data()+h*512);
   for(size_t j=0;j<512;j++){float sum=0;for(size_t t=0;t<=pos;t++)sum+=trace.probabilities[h*(pos+1)+t]*(t==pos?trace.latent[j]:prior[j]);weighted[h*512+j]=sum;}
   quant_matvec(cpu.v_b.type,cpu.v_b.data+h*vb,vb,256,512,weighted.data()+h*512,values.data()+h*256);
  }
  for(size_t i=0;i<2048;i++)residual[i]=input[i]+out[i];
  using M=CudaAllocationLedger::AccessMode;CudaResourceTransaction tx(cuda_allocation_ledger(),0,nullptr,{{weights.id,weights.owner,weights.p,M::READ},{workspace.id,workspace.owner,workspace.p,M::WRITE}});
  tx.submit([&](CudaScopedGroupAccess&a){a.launch([&](void*const* ptr,cudaStream_t s){check(cudaMemcpyAsync((float*)ptr[1]+mla_workspace_input_offset(2),input.data(),input.size()*sizeof(float),cudaMemcpyHostToDevice,s));launch_mla_attention_component((const uint8_t*)ptr[0],total,offsets,(float*)ptr[1],workspace.bytes,2,pos,s);});});tx.complete();workspace.read(data.data());
  auto compare=[&](const char*name,const std::vector<float>&ref,size_t offset,float tolerance){float max=0;for(size_t i=0;i<ref.size();i++){float x=data[offset+i];if(!std::isfinite(x))throw std::runtime_error(std::string(name)+" nonfinite");float e=std::abs(x-ref[i]);max=std::max(max,e);if(e>tolerance+tolerance*std::abs(ref[i]))throw std::runtime_error(std::string(name)+" mismatch at "+std::to_string(i)+" error="+std::to_string(e));}std::cout<<" "<<name<<"="<<max;};
  std::cout<<"position="<<pos;compare("q_a",qa,mla_workspace_qa_offset(2),2e-4f);compare("q_norm",qnorm,mla_workspace_qnorm_offset(2),2e-4f);compare("kv_a",kv,mla_workspace_kv_offset(2),2e-4f);compare("absorbed",absorbed,mla_workspace_absorbed_offset(2),3e-4f);compare("weighted",weighted,mla_workspace_weighted_offset(2),3e-4f);compare("values",values,mla_workspace_values_offset(2),3e-4f);compare("residual",residual,mla_workspace_residual_offset(2),3e-4f);compare("query",trace.query,mla_workspace_query_offset(2),2e-4f);compare("latent",trace.latent,mla_workspace_latent_offset(2),2e-4f);compare("key",trace.rotary_key,mla_workspace_key_offset(2),2e-4f);compare("scores",trace.scores,mla_workspace_scores_offset(2),3e-4f);compare("probabilities",trace.probabilities,mla_workspace_prob_offset(2),3e-4f);compare("output",trace.output,mla_workspace_output_offset(2),3e-4f);std::cout<<"\n";prior=trace.latent;
 }
 std::cout<<"PASS complete real checkpoint MLA component, two cached positions\n";
 }catch(const std::exception&e){std::cerr<<"FAIL "<<e.what()<<"\n";return 1;}}
