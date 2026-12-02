#include "hybrid_moe_bf16.h"
#include <cuda_bf16.h>
#include <cuda_runtime.h>
#include <algorithm>
#include <cmath>
#include <limits>
#include <mutex>
#include <stdexcept>
#include <string>

namespace neurx::cuda::hybrid {
namespace {
using B=__nv_bfloat16;
void ck(cudaError_t e){if(e!=cudaSuccess)throw std::runtime_error(cudaGetErrorString(e));}
float silu(float x){return x/(1.f+std::exp(-x));}
int blocks(int n){return (n+255)/256;}
__device__ float f(B x){return __bfloat162float(x);}
__device__ B b(float x){return __float2bfloat16_rn(x);}
inline B hb(float x){return __float2bfloat16_rn(x);}
void finite(const std::vector<float>& values,const char* what){
  for(float v:values)if(!std::isfinite(v))throw std::invalid_argument(std::string("nonfinite ")+what);
}
__global__ void cast_bf16(const float* src,B* dst,int n){
  int i=blockIdx.x*blockDim.x+threadIdx.x;
  if(i<n)dst[i]=b(src[i]);
}
__global__ void linear_router(const B* x,const B* w,float* logits,int tokens,int hidden,int experts){
  int i=blockIdx.x*blockDim.x+threadIdx.x;
  if(i>=tokens*experts)return;
  int t=i/experts,e=i%experts;
  float sum=0;
  for(int h=0;h<hidden;++h)sum+=f(x[t*hidden+h])*f(w[e*hidden+h]);
  logits[i]=sum;
}
__global__ void clear(float* out,int n){
  int i=blockIdx.x*blockDim.x+threadIdx.x;
  if(i<n)out[i]=0;
}
__global__ void clear_bf16(B* out,int n){
  int i=blockIdx.x*blockDim.x+threadIdx.x;
  if(i<n)out[i]=b(0.f);
}
__global__ void shared_gate_up(const B* x,const B* gate_w,const B* up_w,float* gate,float* up,int hidden,int inter){
  int i=blockIdx.x*blockDim.x+threadIdx.x;
  if(i>=inter)return;
  float g=0,u=0;
  for(int h=0;h<hidden;++h){
    float xv=f(x[h]);
    g+=xv*f(gate_w[i*hidden+h]);
    u+=xv*f(up_w[i*hidden+h]);
  }
  gate[i]=g;up[i]=u;
}
__global__ void shared_down(const float* gate,const float* up,const B* down,float* out,int hidden,int inter){
  int h=blockIdx.x*blockDim.x+threadIdx.x;
  if(h>=hidden)return;
  float sum=0;
  for(int i=0;i<inter;++i)sum+=f(down[h*inter+i])*(gate[i]/(1.f+expf(-gate[i]))*up[i]);
  out[h]=sum;
}
__global__ void shared_gate_scalar(const B* x,const B* w,float* out,int hidden){
  float s=0;
  for(int h=0;h<hidden;++h)s+=f(x[h])*f(w[h]);
  out[0]=1.f/(1.f+expf(-s));
}
__global__ void scale_vec(float* out,const float* scale,int n){
  int i=blockIdx.x*blockDim.x+threadIdx.x;
  if(i<n)out[i]*=scale[0];
}
__global__ void expert_gate_up(const B* x,const B* gate_up,float* gate,float* up,int hidden,int inter){
  int i=blockIdx.x*blockDim.x+threadIdx.x;
  if(i>=inter)return;
  float g=0,u=0;
  for(int h=0;h<hidden;++h){
    float xv=f(x[h]);
    g+=xv*f(gate_up[i*hidden+h]);
    u+=xv*f(gate_up[(inter+i)*hidden+h]);
  }
  gate[i]=g;up[i]=u;
}
__global__ void expert_down_accum(const float* gate,const float* up,const B* down,float weight,float* out,int hidden,int inter){
  int h=blockIdx.x*blockDim.x+threadIdx.x;
  if(h>=hidden)return;
  float sum=0;
  for(int i=0;i<inter;++i)sum+=f(down[h*inter+i])*(gate[i]/(1.f+expf(-gate[i]))*up[i]);
  out[h]+=weight*sum;
}
__global__ void add(float* a,const float* b,int n){
  int i=blockIdx.x*blockDim.x+threadIdx.x;
  if(i<n)a[i]+=b[i];
}
__global__ void bf16_round_inplace(float* v,int n){
  int i=blockIdx.x*blockDim.x+threadIdx.x;
  if(i<n)v[i]=f(b(v[i]));
}
}

void launch_router_bf16(const void* input,const void* weight,float* output,
                        int tokens,int hidden,int experts,cudaStream_t stream) {
  linear_router<<<blocks(tokens*experts),256,0,stream>>>(static_cast<const B*>(input),
      static_cast<const B*>(weight),output,tokens,hidden,experts);
  ck(cudaGetLastError());
}

struct MoESession::Impl {
  MoEConfig c;
  uint64_t budget=0,headroom=0,used=0;
  int device=0;
  std::mutex mutex;
  std::vector<void*> allocations;
  B *router=nullptr,*shared_gate_w=nullptr,*shared_gate_proj=nullptr,*shared_up_proj=nullptr,*shared_down_proj=nullptr;
  B *x_bf16=nullptr,*expert_gate_up_bf16=nullptr,*expert_down_bf16=nullptr;
  float *router_logits=nullptr,*routed_output=nullptr,*shared_output=nullptr,*final_output=nullptr;
  float *tmp_gate=nullptr,*tmp_up=nullptr,*tmp_scale=nullptr;

  Impl(const MoEConfig& config,uint64_t b,uint64_t h):c(config),budget(b),headroom(h){ck(cudaGetDevice(&device));}
  ~Impl(){
    int previous=0;cudaGetDevice(&previous);cudaSetDevice(device);
    for(void* p:allocations)cudaFree(p);
    cudaSetDevice(previous);
  }
  void same(){
    int d=0;ck(cudaGetDevice(&d));
    if(d!=device)throw std::runtime_error("session device mismatch");
  }
  template<class T>T* alloc(uint64_t count){
    if(!count || count>std::numeric_limits<uint64_t>::max()/sizeof(T))throw std::invalid_argument("allocation overflow");
    uint64_t bytes=count*sizeof(T);
    size_t free=0,total=0;ck(cudaMemGetInfo(&free,&total));
    if(used>budget || bytes>budget-used || headroom>free || bytes>free-headroom)throw std::runtime_error("GPU memory admission rejected");
    T* p=nullptr;ck(cudaMalloc(&p,bytes));allocations.push_back(p);used+=bytes;return p;
  }
  B* upload_bf16(const std::vector<float>& values,uint64_t expected,const char* what){
    if(values.size()!=expected)throw std::invalid_argument(std::string("shape mismatch: ")+what);
    finite(values,what);
    auto* out=alloc<B>(expected);
    std::vector<B> host(expected);
    for(uint64_t i=0;i<expected;++i)host[i]=hb(values[i]);
    ck(cudaMemcpy(out,host.data(),expected*sizeof(B),cudaMemcpyHostToDevice));
    return out;
  }
  void upload_into(B* target,const std::vector<float>& values,uint64_t expected,const char* what){
    if(values.size()!=expected)throw std::invalid_argument(std::string("shape mismatch: ")+what);
    finite(values,what);
    std::vector<B> host(expected);
    for(uint64_t i=0;i<expected;++i)host[i]=hb(values[i]);
    ck(cudaMemcpy(target,host.data(),expected*sizeof(B),cudaMemcpyHostToDevice));
  }
  void read(const float* ptr,std::vector<float>& out,int n){
    out.resize(size_t(n));ck(cudaMemcpy(out.data(),ptr,size_t(n)*sizeof(float),cudaMemcpyDeviceToHost));
    finite(out,"result");
  }
  void read(const int32_t* ptr,std::vector<int32_t>& out,int n){
    out.resize(size_t(n));ck(cudaMemcpy(out.data(),ptr,size_t(n)*sizeof(int32_t),cudaMemcpyDeviceToHost));
  }
};

MoESession::MoESession(const MoEConfig& config,const MoEWeights& weights,uint64_t budget,uint64_t headroom){
  if(config.hidden<=0 || config.experts<=0 || config.top_k<=0 || config.top_k>config.experts || config.intermediate<=0 || config.shared_intermediate<=0)
    throw std::invalid_argument("invalid MoE config");
  if(config.hidden>65536 || config.experts>4096 || config.intermediate>65536 || config.shared_intermediate>65536)
    throw std::invalid_argument("MoE dimension limit");
  impl_=std::make_unique<Impl>(config,budget,headroom);
  auto& s=*impl_;
  s.router=s.upload_bf16(weights.router,uint64_t(config.experts)*config.hidden,"router");
  s.shared_gate_w=s.upload_bf16(weights.shared_gate,config.hidden,"shared_gate");
  s.shared_gate_proj=s.upload_bf16(weights.shared_gate_proj,uint64_t(config.shared_intermediate)*config.hidden,"shared_gate_proj");
  s.shared_up_proj=s.upload_bf16(weights.shared_up_proj,uint64_t(config.shared_intermediate)*config.hidden,"shared_up_proj");
  s.shared_down_proj=s.upload_bf16(weights.shared_down_proj,uint64_t(config.hidden)*config.shared_intermediate,"shared_down_proj");
  s.expert_gate_up_bf16=s.alloc<B>(uint64_t(2*config.intermediate)*config.hidden);
  s.expert_down_bf16=s.alloc<B>(uint64_t(config.hidden)*config.intermediate);
  s.tmp_gate=s.alloc<float>(std::max(config.intermediate,config.shared_intermediate));
  s.tmp_up=s.alloc<float>(std::max(config.intermediate,config.shared_intermediate));
  s.tmp_scale=s.alloc<float>(1);
}
MoESession::~MoESession()=default;
uint64_t MoESession::allocated_bytes() const { return impl_->used; }

MoETrace MoESession::forward(const std::vector<float>& input,const std::function<ExpertWeights(int32_t)>& expert_loader){
  auto& s=*impl_;std::lock_guard<std::mutex> lock(s.mutex);s.same();
  const auto& c=s.c;
  if(input.empty() || input.size()%size_t(c.hidden))throw std::invalid_argument("input shape mismatch");
  int tokens=int(input.size()/size_t(c.hidden));
  finite(input,"input");
  std::vector<void*> tmp;
  auto dalloc=[&](size_t bytes){
    void* p=nullptr;ck(cudaMalloc(&p,bytes));tmp.push_back(p);return p;
  };
  auto cleanup=[&](){for(void* p:tmp)cudaFree(p);tmp.clear();};
  try{
  s.x_bf16=static_cast<B*>(dalloc(input.size()*sizeof(B)));
  std::vector<B> xh(input.size());
  for(size_t i=0;i<input.size();++i)xh[i]=hb(input[i]);
  ck(cudaMemcpy(s.x_bf16,xh.data(),xh.size()*sizeof(B),cudaMemcpyHostToDevice));
  s.router_logits=static_cast<float*>(dalloc(size_t(tokens)*c.experts*sizeof(float)));
  auto* top_indices=static_cast<int32_t*>(dalloc(size_t(tokens)*c.top_k*sizeof(int32_t)));
  auto* top_weights=static_cast<float*>(dalloc(size_t(tokens)*c.top_k*sizeof(float)));
  auto* first_down=static_cast<float*>(dalloc(size_t(c.hidden)*sizeof(float)));
  s.routed_output=static_cast<float*>(dalloc(size_t(tokens)*c.hidden*sizeof(float)));
  s.shared_output=static_cast<float*>(dalloc(size_t(tokens)*c.hidden*sizeof(float)));
  s.final_output=static_cast<float*>(dalloc(size_t(tokens)*c.hidden*sizeof(float)));
  clear<<<blocks(tokens*c.hidden),256>>>(s.routed_output,tokens*c.hidden);
  clear<<<blocks(tokens*c.hidden),256>>>(s.shared_output,tokens*c.hidden);
  clear<<<blocks(tokens*c.hidden),256>>>(s.final_output,tokens*c.hidden);
  linear_router<<<blocks(tokens*c.experts),256>>>(s.x_bf16,s.router,s.router_logits,tokens,c.hidden,c.experts);
  ck(cudaGetLastError());

  std::vector<float> host_logits(size_t(tokens)*c.experts);
  ck(cudaMemcpy(host_logits.data(),s.router_logits,host_logits.size()*sizeof(float),cudaMemcpyDeviceToHost));
  std::vector<int32_t> host_indices(size_t(tokens)*c.top_k);
  std::vector<float> host_weights(size_t(tokens)*c.top_k);
  std::vector<float> host_probs(size_t(tokens)*c.experts);
  for(int t=0;t<tokens;++t){
    auto* log=&host_logits[size_t(t)*c.experts];
    auto* probs=&host_probs[size_t(t)*c.experts];
    float max_v=*std::max_element(log,log+c.experts);
    double den=0;
    for(int e=0;e<c.experts;++e){double v=std::exp(double(log[e]-max_v));probs[e]=float(v);den+=v;}
    if(!(den>0) || !std::isfinite(den))throw std::runtime_error("router softmax failed");
    for(int e=0;e<c.experts;++e)probs[e]=float(double(probs[e])/den);
    std::vector<int32_t> ord(c.experts);
    for(int e=0;e<c.experts;++e)ord[e]=e;
    std::partial_sort(ord.begin(),ord.begin()+c.top_k,ord.end(),[&](int32_t a,int32_t b){
      if(probs[a]==probs[b])return a<b;
      return probs[a]>probs[b];
    });
    float sum=0;
    for(int k=0;k<c.top_k;++k)sum+=probs[ord[k]];
    if(!(sum>0) || !std::isfinite(sum))throw std::runtime_error("router topk normalization failed");
    for(int k=0;k<c.top_k;++k){
      host_indices[size_t(t)*c.top_k+k]=ord[k];
      host_weights[size_t(t)*c.top_k+k]=probs[ord[k]]/sum;
    }
  }
  ck(cudaMemcpy(top_indices,host_indices.data(),host_indices.size()*sizeof(int32_t),cudaMemcpyHostToDevice));
  ck(cudaMemcpy(top_weights,host_weights.data(),host_weights.size()*sizeof(float),cudaMemcpyHostToDevice));
  MoETrace trace;
  for(int t=0;t<tokens;++t){
    const B* x_token=s.x_bf16+size_t(t)*c.hidden;
    float* routed=s.routed_output+size_t(t)*c.hidden;
    float* shared=s.shared_output+size_t(t)*c.hidden;
    shared_gate_up<<<blocks(c.shared_intermediate),256>>>(x_token,s.shared_gate_proj,s.shared_up_proj,s.tmp_gate,s.tmp_up,c.hidden,c.shared_intermediate);
    shared_down<<<blocks(c.hidden),256>>>(s.tmp_gate,s.tmp_up,s.shared_down_proj,shared,c.hidden,c.shared_intermediate);
    shared_gate_scalar<<<1,1>>>(x_token,s.shared_gate_w,s.tmp_scale,c.hidden);
    if(t==0){
      s.read(s.tmp_gate,trace.first_shared_pre_gate,c.shared_intermediate);
      s.read(s.tmp_up,trace.first_shared_up,c.shared_intermediate);
      s.read(s.tmp_scale,trace.first_shared_gate,1);
      s.read(shared,trace.first_shared_down,c.hidden);
    }
    scale_vec<<<blocks(c.hidden),256>>>(shared,s.tmp_scale,c.hidden);
    for(int k=0;k<c.top_k;++k){
      int32_t expert_id=host_indices[size_t(t)*c.top_k+k];
      float route_w=host_weights[size_t(t)*c.top_k+k];
      ExpertWeights ew=expert_loader(expert_id);
      if(ew.gate_up.size()!=size_t(2*c.intermediate)*c.hidden || ew.down.size()!=size_t(c.hidden)*c.intermediate)
        throw std::invalid_argument("expert weight shape mismatch");
      s.upload_into(s.expert_gate_up_bf16,ew.gate_up,ew.gate_up.size(),"expert gate_up");
      s.upload_into(s.expert_down_bf16,ew.down,ew.down.size(),"expert down");
      expert_gate_up<<<blocks(c.intermediate),256>>>(x_token,s.expert_gate_up_bf16,s.tmp_gate,s.tmp_up,c.hidden,c.intermediate);
      if(t==0 && k==0){
        clear<<<blocks(c.hidden),256>>>(first_down,c.hidden);
        expert_down_accum<<<blocks(c.hidden),256>>>(s.tmp_gate,s.tmp_up,s.expert_down_bf16,1.f,first_down,c.hidden,c.intermediate);
        s.read(s.tmp_gate,trace.first_expert_gate,c.intermediate);
        s.read(s.tmp_up,trace.first_expert_up,c.intermediate);
        trace.first_expert_silu.resize(size_t(c.intermediate));
        for(size_t i=0;i<trace.first_expert_silu.size();++i)trace.first_expert_silu[i]=silu(trace.first_expert_gate[i]);
        s.read(first_down,trace.first_expert_down,c.hidden);
      }
      expert_down_accum<<<blocks(c.hidden),256>>>(s.tmp_gate,s.tmp_up,s.expert_down_bf16,route_w,routed,c.hidden,c.intermediate);
    }
    add<<<blocks(c.hidden),256>>>(s.final_output+size_t(t)*c.hidden,routed,c.hidden);
    add<<<blocks(c.hidden),256>>>(s.final_output+size_t(t)*c.hidden,shared,c.hidden);
    bf16_round_inplace<<<blocks(c.hidden),256>>>(s.router_logits+size_t(t)*c.experts,c.experts);
    bf16_round_inplace<<<blocks(c.top_k),256>>>(top_weights+size_t(t)*c.top_k,c.top_k);
    bf16_round_inplace<<<blocks(c.hidden),256>>>(routed,c.hidden);
    bf16_round_inplace<<<blocks(c.hidden),256>>>(shared,c.hidden);
    bf16_round_inplace<<<blocks(c.hidden),256>>>(s.final_output+size_t(t)*c.hidden,c.hidden);
  }
  ck(cudaDeviceSynchronize());
  s.read(s.router_logits,trace.router_logits,tokens*c.experts);
  s.read(top_indices,trace.top_indices,tokens*c.top_k);
  s.read(top_weights,trace.top_weights,tokens*c.top_k);
  s.read(s.routed_output,trace.routed_output,tokens*c.hidden);
  s.read(s.shared_output,trace.shared_output,tokens*c.hidden);
  s.read(s.final_output,trace.output,tokens*c.hidden);
  cleanup();
  return trace;
  }catch(...){
    cleanup();
    throw;
  }
}
}

