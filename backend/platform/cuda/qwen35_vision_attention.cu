#include "qwen35_vision_attention.h"
#include "qwen35_vision_observer.h"
#include "qwen35_vision_patch.h"
#include <cuda_bf16.h>
#include <cuda_runtime.h>
#include <climits>
#include <cmath>
#include <cstdint>
#include <stdexcept>
namespace neurx::cuda::hybrid {
namespace {
void check(cudaError_t e){if(e!=cudaSuccess)throw std::runtime_error(cudaGetErrorString(e));}
__device__ float bf(float x){return __bfloat162float(__float2bfloat16_rn(x));}
struct Buffer {float* p=nullptr;explicit Buffer(size_t n){check(cudaMalloc(&p,n*sizeof(float)));}~Buffer(){if(p)cudaFree(p);}Buffer(const Buffer&)=delete;Buffer& operator=(const Buffer&)=delete;};
__global__ void rotate(float* x,int n,int h,int heads,int dim,int gh,int gw,int merge){
 int i=blockIdx.x*blockDim.x+threadIdx.x,half=dim/2;if(i>=n*heads*2*half)return;
 int f=i%half,head=(i/half)%heads,kind=(i/half/heads)%2,row=i/half/heads/2;
 int cell=row/(merge*merge),local=row%(merge*merge);
 int y=(cell/(gw/merge))*merge+local/merge,xpos=(cell%(gw/merge))*merge+local%merge;
 int position=f<dim/4?y:xpos,freq=f%(dim/4);
 float angle=position*powf(10000.0f,-4.0f*freq/dim),cs=cosf(angle),sn=sinf(angle);
 size_t base=size_t(row)*3*h+kind*h+head*dim;float a=x[base+f],b=x[base+half+f];
 x[base+f]=bf(a*cs-b*sn);x[base+half+f]=bf(b*cs+a*sn);
}
__global__ void attention(const float* qkv,float* scores,float* output,int n,int h,int heads,int dim){
 int i=blockIdx.x*blockDim.x+threadIdx.x;if(i>=n*heads)return;int row=i/heads,head=i%heads;
 float* scratch=scores+size_t(i)*n;float maximum=-INFINITY;const float scale=rsqrtf(float(dim));
 for(int k=0;k<n;++k){float dot=0;for(int d=0;d<dim;++d)dot+=qkv[size_t(row)*3*h+head*dim+d]*qkv[size_t(k)*3*h+h+head*dim+d];
  float score=bf(bf(dot)*scale);scratch[k]=score;maximum=fmaxf(maximum,score);}
 float denom=0;for(int k=0;k<n;++k)denom+=expf(scratch[k]-maximum);
 for(int d=0;d<dim;++d){float sum=0;for(int k=0;k<n;++k)sum+=bf(expf(scratch[k]-maximum)/denom)*qkv[size_t(k)*3*h+2*h+head*dim+d];output[size_t(row)*h+head*dim+d]=bf(sum);}
}
}
std::vector<float> qwen35_vision_attention(const std::vector<float>& input,
    const std::vector<float>& qw,const std::vector<float>& qb,const std::vector<float>& ow,const std::vector<float>& ob,
    int gh,int gw,int merge,int heads,int hidden){
 if(gh<=0||gw<=0||merge<=0||heads<=0||hidden<=0||gh%merge||gw%merge||hidden%heads||
    (hidden/heads)%4||int64_t(gh)*gw>1024||input.size()!=uint64_t(gh)*gw*hidden||hidden>INT_MAX/3)
  throw std::invalid_argument("invalid single-image vision attention shape");
 VisionObserverScope attention_scope(vision_observer_layer,"attention");
 int n=gh*gw,dim=hidden/heads;
 std::vector<float> qkv; { VisionObserverScope scope(vision_observer_layer,"qkv");qkv=qwen35_vision_patch_embed(input,qw,qb,hidden,3*hidden); }
 size_t scores=size_t(n)*heads*n, out_size=size_t(n)*hidden;
 uint64_t bytes=(uint64_t(qkv.size())+scores+out_size)*sizeof(float);size_t free=0,total=0;check(cudaMemGetInfo(&free,&total));
 constexpr uint64_t headroom=512ULL<<20;if(free<headroom||bytes>free-headroom)throw std::runtime_error("vision attention GPU admission rejected");
 Buffer dq(qkv.size()),ds(scores),out(out_size);
 check(cudaMemcpy(dq.p,qkv.data(),qkv.size()*sizeof(float),cudaMemcpyHostToDevice));
 int work=n*heads*2*(dim/2);rotate<<<(work+255)/256,256>>>(dq.p,n,hidden,heads,dim,gh,gw,merge);check(cudaGetLastError());
 observe_vision_device("rope_output",dq.p,n,3*hidden);
 attention<<<(n*heads+127)/128,128>>>(dq.p,ds.p,out.p,n,hidden,heads,dim);check(cudaGetLastError());
 observe_vision_device("av_output",out.p,n,hidden);
 std::vector<float> attended(out_size);check(cudaMemcpy(attended.data(),out.p,out_size*sizeof(float),cudaMemcpyDeviceToHost));
 { VisionObserverScope scope(vision_observer_layer,"projection");return qwen35_vision_patch_embed(attended,ow,ob,hidden,hidden); }
}
}
