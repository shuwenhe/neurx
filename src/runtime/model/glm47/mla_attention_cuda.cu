#include "mla_attention_cuda.h"
#include "quant_cuda.h"
#include <cuda_runtime.h>
#include <stdexcept>
#include <cmath>
namespace neurx::glm47 {
namespace {
// Float offsets: input, q_a, q_norm, q, kv, normalized latent, key, absorbed
// query, weighted latent, expanded values, scores, probabilities, output,
// residual, cached latent and cached rotary key.
struct Layout{size_t x,qa,qn,q,kv,lat,key,qabs,weighted,values,scores,probs,out,residual,cache_lat,cache_key,end;};
Layout layout(size_t c){if(!c||c>2048)throw std::invalid_argument("unsupported MLA component capacity");Layout l{};size_t n=0;auto add=[&](size_t k){size_t old=n;n+=k;return old;};l.x=add(2048);l.qa=add(768);l.qn=add(768);l.q=add(5120);l.kv=add(576);l.lat=add(512);l.key=add(64);l.qabs=add(10240);l.weighted=add(10240);l.values=add(5120);l.scores=add(20*c);l.probs=add(20*c);l.out=add(2048);l.residual=add(2048);l.cache_lat=add(c*512);l.cache_key=add(c*64);l.end=n;return l;}
void check(cudaError_t e){if(e!=cudaSuccess)throw std::runtime_error(cudaGetErrorString(e));}
__global__ void rotary(float* q,const float* kv,float* key,size_t pos){unsigned i=threadIdx.x+blockIdx.x*blockDim.x;if(i>=21*32)return;unsigned h=i/32,k=i%32;double angle=double(pos)*pow(1000000.0,-double(2*k)/64.0),c=cos(angle),s=sin(angle);float*a=h<20?q+h*256+192:key;float x=h<20?a[2*k]:kv[512+2*k],y=h<20?a[2*k+1]:kv[512+2*k+1];a[2*k]=float(x*c-y*s);a[2*k+1]=float(x*s+y*c);}
__global__ void attention(const float* q,const float* qa,const float* lat,const float* key,const float* cache,const float* kc,size_t pos,float* scores,float* probs,float* weighted){unsigned h=threadIdx.x+blockIdx.x*blockDim.x;if(h>=20)return;size_t count=pos+1;float max=-INFINITY;for(size_t t=0;t<count;t++){const float*l=t==pos?lat:cache+t*512;const float*k=t==pos?key:kc+t*64;float sum=0;for(size_t j=0;j<512;j++)sum+=qa[h*512+j]*l[j];for(size_t j=0;j<64;j++)sum+=q[h*256+192+j]*k[j];float v=sum*(1.f/16.f);scores[h*count+t]=v;if(v>max)max=v;}double den=0;for(size_t t=0;t<count;t++){float p=expf(scores[h*count+t]-max);probs[h*count+t]=p;den+=p;}for(size_t t=0;t<count;t++)probs[h*count+t]=float(probs[h*count+t]/den);for(size_t j=0;j<512;j++){float sum=0;for(size_t t=0;t<count;t++){const float*l=t==pos?lat:cache+t*512;sum+=probs[h*count+t]*l[j];}weighted[h*512+j]=sum;}}
__global__ void finish(const float* x,const float* y,const float* lat,const float* key,float* residual,float* cache,float* kc,size_t pos){unsigned i=threadIdx.x+blockIdx.x*blockDim.x;if(i<2048)residual[i]=x[i]+y[i];if(i<512)cache[pos*512+i]=lat[i];if(i<64)kc[pos*64+i]=key[i];}
}
size_t mla_attention_workspace_bytes(size_t c){return layout(c).end*sizeof(float);}size_t mla_workspace_qa_offset(size_t c){return layout(c).qa;}size_t mla_workspace_qnorm_offset(size_t c){return layout(c).qn;}size_t mla_workspace_kv_offset(size_t c){return layout(c).kv;}size_t mla_workspace_absorbed_offset(size_t c){return layout(c).qabs;}size_t mla_workspace_weighted_offset(size_t c){return layout(c).weighted;}size_t mla_workspace_values_offset(size_t c){return layout(c).values;}size_t mla_workspace_input_offset(size_t c){return layout(c).x;}size_t mla_workspace_query_offset(size_t c){return layout(c).q;}size_t mla_workspace_latent_offset(size_t c){return layout(c).lat;}size_t mla_workspace_key_offset(size_t c){return layout(c).key;}size_t mla_workspace_scores_offset(size_t c){return layout(c).scores;}size_t mla_workspace_prob_offset(size_t c){return layout(c).probs;}size_t mla_workspace_output_offset(size_t c){return layout(c).out;}size_t mla_workspace_residual_offset(size_t c){return layout(c).residual;}
void launch_mla_attention_component(const uint8_t* w,size_t bytes,const std::vector<size_t>& o,float* a,size_t ab,size_t cap,size_t pos,cudaStream_t s){
 auto l=layout(cap);if(!w||!a||o.size()!=8||ab<l.end*sizeof(float)||pos>=cap)throw std::invalid_argument("invalid MLA component buffers");
 if((reinterpret_cast<uintptr_t>(w)+o[1])%alignof(float)||(reinterpret_cast<uintptr_t>(w)+o[4])%alignof(float))throw std::invalid_argument("misaligned MLA normalization weights");
 // Required GGUF weights in fixed layer order: q_a, q_norm, q_b, kv_a,
 // kv_norm, k_b (20 Q5_0 heads), v_b (20 Q4_K heads), output Q4_K.
 const size_t sizes[]={884736,3072,2211840,663552,2048,1351680,1474560,5898240};for(size_t i=0;i<8;i++)if(o[i]>bytes||sizes[i]>bytes-o[i]||(i&&o[i]<o[i-1]+sizes[i-1]))throw std::invalid_argument("invalid MLA weight range");
 auto mv=[&](int type,const uint8_t* m,size_t mb,size_t rows,size_t cols,const float* x,float* y){launch_quant_matmul(type,m,mb,rows,cols,x,1,cols*sizeof(float),y,rows*sizeof(float),s);};
 mv(12,w+o[0],sizes[0],768,2048,a+l.x,a+l.qa);launch_rms_norm_fp32(a+l.qa,768*4,(const float*)(w+o[1]),sizes[1],768,1e-6f,a+l.qn,768*4,s);
 mv(12,w+o[2],sizes[2],5120,768,a+l.qn,a+l.q);mv(12,w+o[3],sizes[3],576,2048,a+l.x,a+l.kv);launch_rms_norm_fp32(a+l.kv,512*4,(const float*)(w+o[4]),sizes[4],512,1e-6f,a+l.lat,512*4,s);
 rotary<<<6,128,0,s>>>(a+l.q,a+l.kv,a+l.key,pos);check(cudaGetLastError());
 for(size_t h=0;h<20;h++)mv(6,w+o[5]+h*67584,67584,512,192,a+l.q+h*256,a+l.qabs+h*512);
 attention<<<1,32,0,s>>>(a+l.q,a+l.qabs,a+l.lat,a+l.key,a+l.cache_lat,a+l.cache_key,pos,a+l.scores,a+l.probs,a+l.weighted);check(cudaGetLastError());
 for(size_t h=0;h<20;h++)mv(12,w+o[6]+h*73728,73728,256,512,a+l.weighted+h*512,a+l.values+h*256);
 mv(12,w+o[7],sizes[7],2048,5120,a+l.values,a+l.out);
 finish<<<16,128,0,s>>>(a+l.x,a+l.out,a+l.lat,a+l.key,a+l.residual,a+l.cache_lat,a+l.cache_key,pos);check(cudaGetLastError());
}
}
