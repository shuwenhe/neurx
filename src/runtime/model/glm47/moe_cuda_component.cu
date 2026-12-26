#include "moe_cuda_component.h"
#include "quant_cuda.h"
#include <cuda_runtime.h>
#include <stdexcept>
namespace neurx::glm47 {
namespace {
constexpr size_t X=0,L=X+2048,IDS=L+64,WT=IDS+4,G=WT+4,U=G+1536,Z=U+1536,OUT=Z+5*2048,END=OUT+2048;
constexpr size_t GS=1769472,US=1769472,DS=2580480,SLICE=GS+US+DS;
void check(cudaError_t e){if(e!=cudaSuccess)throw std::runtime_error(cudaGetErrorString(e));}
__global__ void router(const float* weights,const float* x,float* logits){size_t row=threadIdx.x+blockIdx.x*blockDim.x;if(row>=64)return;float sum=0;for(size_t i=0;i<2048;i++)sum+=weights[row*2048+i]*x[i];logits[row]=sum;}
__global__ void select(const float* logits,const float* bias,float* ids,float* out){if(blockIdx.x||threadIdx.x)return;float p[64];for(int i=0;i<64;i++){float v=logits[i];p[i]=v>=0?1.f/(1.f+expf(-v)):expf(v)/(1.f+expf(v));}double sum=1e-20;for(int k=0;k<4;k++){int best=-1;float bestscore=0;for(int i=0;i<64;i++){bool used=false;for(int j=0;j<k;j++)if(int(ids[j])==i)used=true;float score=p[i]+bias[i];if(!used&&(best<0||score>bestscore||(score==bestscore&&i<best))){best=i;bestscore=score;}}ids[k]=float(best);out[k]=p[best];sum+=p[best];}for(int k=0;k<4;k++)out[k]=float(1.8*double(out[k])/sum);}
__global__ void activate(float* g,const float* u){size_t i=threadIdx.x+blockIdx.x*blockDim.x;if(i>=1536)return;float v=g[i];g[i]=(v>=0?v/(1+expf(-v)):v*expf(v)/(1+expf(v)))*u[i];}
__global__ void aggregate(const float* weights,const float* z,float* out){size_t i=threadIdx.x+blockIdx.x*blockDim.x;if(i>=2048)return;float x=0;for(int k=0;k<4;k++)x+=weights[k]*z[k*2048+i];out[i]=x+z[4*2048+i];}
}
size_t moe_workspace_bytes(){return END*sizeof(float);}size_t moe_input_offset(){return X;}size_t moe_logits_offset(){return L;}size_t moe_ids_offset(){return IDS;}size_t moe_weights_offset(){return WT;}size_t moe_output_offset(){return OUT;}
void launch_moe_router_component(const uint8_t* w,size_t wb,float* a,size_t ab,cudaStream_t s){if(!w||!a||wb<64*2048*sizeof(float)+64*sizeof(float)||ab<moe_workspace_bytes())throw std::invalid_argument("invalid MoE router buffers");router<<<1,64,0,s>>>((const float*)w,a+X,a+L);check(cudaGetLastError());select<<<1,1,0,s>>>(a+L,(const float*)(w+64*2048*sizeof(float)),a+IDS,a+WT);check(cudaGetLastError());}
void launch_moe_single_expert_typed(const uint8_t* p,size_t wb,uint32_t type,float* a,size_t ab,size_t e,cudaStream_t s){size_t ds=type==12?1769472:type==14?DS:0;if(!p||!a||!ds||wb<GS+US+ds||ab<moe_workspace_bytes()||e>=5)throw std::invalid_argument("invalid MoE expert buffers");launch_quant_matmul(12,p,GS,1536,2048,a+X,1,2048*4,a+G,1536*4,s);launch_quant_matmul(12,p+GS,US,1536,2048,a+X,1,2048*4,a+U,1536*4,s);activate<<<12,128,0,s>>>(a+G,a+U);check(cudaGetLastError());launch_quant_matmul(type,p+GS+US,ds,2048,1536,a+G,1,1536*4,a+Z+e*2048,2048*4,s);}
void launch_moe_single_expert_component(const uint8_t* p,size_t wb,float* a,size_t ab,size_t e,cudaStream_t s){launch_moe_single_expert_typed(p,wb,14,a,ab,e,s);}
void launch_moe_aggregate_component(float* a,size_t ab,cudaStream_t s){if(!a||ab<moe_workspace_bytes())throw std::invalid_argument("invalid MoE aggregate buffers");aggregate<<<16,128,0,s>>>(a+WT,a+Z,a+OUT);check(cudaGetLastError());}
void launch_moe_experts_component(const uint8_t* w,size_t wb,float* a,size_t ab,cudaStream_t s){if(!w||!a||wb<5*SLICE||ab<moe_workspace_bytes())throw std::invalid_argument("invalid MoE expert buffers");for(size_t e=0;e<5;e++)launch_moe_single_expert_component(w+e*SLICE,SLICE,a,ab,e,s);launch_moe_aggregate_component(a,ab,s);}
}
