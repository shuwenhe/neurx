#include "quant_cuda.h"
#include <cuda_fp16.h>
#include <stdexcept>
#include <cmath>
#include <limits>
namespace neurx::glm47 {
namespace {
struct Format {size_t block,stride;};
Format format(uint32_t type){switch(type){case 6:return {32,22};case 12:return {256,144};case 14:return {256,210};default:throw std::invalid_argument("unsupported quantization type");}}
size_t multiply(size_t a,size_t b){if(b && a>SIZE_MAX/b)throw std::invalid_argument("quantized shape overflow");return a*b;}
void check(cudaError_t e){if(e!=cudaSuccess)throw std::runtime_error(cudaGetErrorString(e));}
__device__ float fp16(const uint8_t* p){return __half2float(__ushort_as_half((unsigned short)(unsigned(p[0])|(unsigned(p[1])<<8))));}
__device__ float value(uint32_t type,const uint8_t* b,unsigned i){
 if(type==6){unsigned lo=i<16?b[6+i]&15:b[6+i-16]>>4;unsigned hi=(b[2+i/8]>>(i%8))&1;return fp16(b)*float(int(lo|(hi<<4))-16);}
 if(type==12){unsigned group=i/32,l=i%32;const uint8_t* s=b+4;unsigned scale,min;
  if(group<4){scale=s[group]&63;min=s[group+4]&63;}else{scale=(s[group+4]&15)|((s[group-4]>>6)<<4);min=(s[group+4]>>4)|((s[group]>>6)<<4);}
  unsigned q=b[16+(group/2)*32+l];q=group&1?q>>4:q&15;return fp16(b)*float(scale)*float(q)-fp16(b+2)*float(min);}
 unsigned h=i/128,j=i%128,plane=j/32,l=j%32;unsigned low=b[h*64+l+(plane%2)*32];low=plane<2?low&15:low>>4;unsigned high=(b[128+h*32+l]>>(plane*2))&3;int scale=int(b[192+i/16]);if(scale>=128)scale-=256;return fp16(b+208)*float(scale)*float(int(low|(high<<4))-32);
}
__global__ void rms_kernel(const float* x,const float* w,size_t n,float eps,float* out){
 if(blockIdx.x||threadIdx.x)return;double sum=0;for(size_t i=0;i<n;i++)sum+=double(x[i])*x[i];float scale=float(1.0/sqrt(sum/double(n)+eps));for(size_t i=0;i<n;i++)out[i]=x[i]*scale*w[i];
}
__global__ void dequant_kernel(uint32_t type,const uint8_t* w,size_t n,size_t block,size_t stride,float* out){
 size_t i=size_t(blockIdx.x)*blockDim.x+threadIdx.x;if(i<n)out[i]=value(type,w+(i/block)*stride,unsigned(i%block));
}
__global__ void matmul_kernel(uint32_t type,const uint8_t* w,size_t rows,size_t cols,size_t batch,size_t block,size_t stride,const float* x,float* out){
 size_t index=size_t(blockIdx.x)*blockDim.x+threadIdx.x;if(index>=rows*batch)return;size_t row=index%rows,b=index/rows;const uint8_t* wr=w+row*(cols/block)*stride;const float* input=x+b*cols;float sum=0;
 for(size_t k=0;k<cols;k+=block){const uint8_t* q=wr+(k/block)*stride;for(unsigned j=0;j<block;++j)sum+=value(type,q,j)*input[k+j];}out[index]=sum;
}
unsigned grid(size_t n){size_t blocks=(n-1)/128+1;if(blocks>std::numeric_limits<unsigned>::max())throw std::invalid_argument("CUDA grid too large");return static_cast<unsigned>(blocks);}
}
void launch_rms_norm_fp32(const float* input,size_t inbytes,const float* weights,size_t wbytes,size_t n,float eps,float* out,size_t outbytes,cudaStream_t stream){if(!input||!weights||!out||!n||!std::isfinite(eps)||eps<0)throw std::invalid_argument("invalid RMSNorm input");size_t need=multiply(n,sizeof(float));if(inbytes<need||wbytes<need||outbytes<need)throw std::invalid_argument("truncated RMSNorm buffer");rms_kernel<<<1,1,0,stream>>>(input,weights,n,eps,out);check(cudaGetLastError());}
void launch_quant_dequant(uint32_t type,const uint8_t* w,size_t bytes,size_t n,float* out,size_t outbytes,cudaStream_t stream){auto f=format(type);if(!w||!out||!n||n%f.block||multiply(n/f.block,f.stride)>bytes||multiply(n,sizeof(float))>outbytes)throw std::invalid_argument("invalid dequant input");dequant_kernel<<<grid(n),128,0,stream>>>(type,w,n,f.block,f.stride,out);check(cudaGetLastError());}
void launch_quant_matmul(uint32_t type,const uint8_t* w,size_t bytes,size_t rows,size_t cols,const float* x,size_t batch,size_t inbytes,float* out,size_t outbytes,cudaStream_t stream){auto f=format(type);if(!w||!x||!out||!rows||!cols||!batch||cols%f.block)throw std::invalid_argument("invalid matmul input");size_t rowbytes=multiply(cols/f.block,f.stride);if(multiply(rows,rowbytes)>bytes)throw std::invalid_argument("truncated matrix");if(multiply(multiply(batch,cols),sizeof(float))>inbytes)throw std::invalid_argument("truncated input");size_t count=multiply(rows,batch);if(multiply(count,sizeof(float))>outbytes)throw std::invalid_argument("truncated output");matmul_kernel<<<grid(count),128,0,stream>>>(type,w,rows,cols,batch,f.block,f.stride,x,out);check(cudaGetLastError());}
}
