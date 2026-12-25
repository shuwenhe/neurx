#include "cpu_backend.h"
#include "q4k.h"
#include <algorithm>
#include <cmath>
#include <cstring>
#include <limits>
#include <stdexcept>
#include <vector>
#include <numeric>
namespace neurx::glm47 {
namespace {
float half(const uint8_t* p) {
 unsigned h=unsigned(p[0])|(unsigned(p[1])<<8), e=(h>>10)&31, m=h&1023;
 float x=e==0 ? std::ldexp(float(m),-24) : e==31 ? (m?std::numeric_limits<float>::quiet_NaN():std::numeric_limits<float>::infinity()) : std::ldexp(float(1024+m),int(e)-25);
 return h&0x8000 ? -x : x;
}
}
void decode_q5_0(const uint8_t* b,float* out) {
 if(!b || !out) throw std::invalid_argument("null Q5_0 buffer");
 float d=half(b); for(unsigned i=0;i<32;++i) { unsigned v=(i<16 ? b[6+i]&15 : b[6+i-16]>>4) | (((b[2+i/8]>>(i%8))&1)<<4); out[i]=d*(int(v)-16); }
}
void decode_q6_k(const uint8_t* b,float* out) {
 if(!b || !out) throw std::invalid_argument("null Q6_K buffer");
 float d=half(b+208);
 for(unsigned i=0;i<256;++i) {
  unsigned h=i/128, j=i%128, plane=j/32, l=j%32;
  unsigned low=b[h*64+l+(plane%2)*32]; low=(plane<2 ? low&15 : low>>4);
  unsigned high=(b[128+h*32+l]>>(plane*2))&3;
  int scale=b[192+i/16]; if(scale>=128) scale-=256;
  out[i]=d*float(scale)*float(int(low|(high<<4))-32);
 }
}
void quant_matvec(uint32_t type,const uint8_t* w,size_t bytes,size_t rows,size_t cols,const float* x,float* y) {
 if(!w || !x || !y || !rows || !cols) throw std::invalid_argument("invalid matvec arguments");
 size_t block, stride; switch(type) { case 0:block=1;stride=4;break; case 6:block=32;stride=22;break; case 12:block=256;stride=144;break; case 14:block=256;stride=210;break; default:throw std::invalid_argument("unsupported tensor type"); }
 if(cols%block || cols/block>SIZE_MAX/stride) throw std::invalid_argument("invalid row width");
 size_t rowbytes=cols/block*stride; if(rows>SIZE_MAX/rowbytes || rows*rowbytes>bytes) throw std::invalid_argument("truncated matrix");
 if(type==12) {
  for(size_t r=0;r<rows;r++)
   y[r]=q4_k_dot(w+r*rowbytes,x,cols);
  return;
 }
 float tmp[256]; for(size_t r=0;r<rows;r++) { float sum=0; for(size_t k=0;k<cols;k+=block) {
  const uint8_t* p=w+r*rowbytes+(k/block)*stride;
  if(type==0) { uint32_t u=uint32_t(p[0])|(uint32_t(p[1])<<8)|(uint32_t(p[2])<<16)|(uint32_t(p[3])<<24); std::memcpy(tmp,&u,4); }
  else if(type==6) decode_q5_0(p,tmp); else decode_q6_k(p,tmp);
  for(size_t i=0;i<block;i++) sum+=tmp[i]*x[k+i];
 } y[r]=sum; }
}
void quant_matmul(uint32_t type,const uint8_t* w,size_t bytes,size_t rows,size_t cols,const float* inputs,size_t batch,float* outputs) {
 if(!inputs || !outputs || !batch || !cols || !rows || batch>SIZE_MAX/cols || batch>SIZE_MAX/rows) throw std::invalid_argument("invalid matmul arguments");
 for(size_t i=0;i<batch;i++) quant_matvec(type,w,bytes,rows,cols,inputs+i*cols,outputs+i*rows);
}
void rms_norm(const float* x,const float* w,float* y,size_t n,float eps) {
 if(!x || !w || !y || !n || !(eps>=0)) throw std::invalid_argument("invalid RMSNorm arguments");
 double sum=0; for(size_t i=0;i<n;i++) sum+=double(x[i])*x[i]; double denom=sum/double(n)+eps; if(!(denom>0) || !std::isfinite(denom)) throw std::invalid_argument("invalid RMSNorm magnitude"); float s=float(1/std::sqrt(denom)); for(size_t i=0;i<n;i++) y[i]=x[i]*s*w[i];
}
void softmax(const float* x,float* y,size_t n) {
 if(!x || !y || !n) throw std::invalid_argument("invalid softmax arguments");
 float m=*std::max_element(x,x+n); if(!std::isfinite(m)) throw std::invalid_argument("nonfinite softmax input"); double sum=0; for(size_t i=0;i<n;i++) { if(std::isnan(x[i])) throw std::invalid_argument("nan softmax input"); y[i]=std::exp(x[i]-m); sum+=y[i]; } for(size_t i=0;i<n;i++) y[i]=float(y[i]/sum);
}
void causal_attention(const float* q,const float* keys,const float* values,size_t stored,size_t visible,size_t kd,size_t vd,float scale,float* out) {
 if(!q || !keys || !values || !out || !stored || !visible || visible>stored || !kd || !vd || !std::isfinite(scale) || stored>SIZE_MAX/kd || stored>SIZE_MAX/vd) throw std::invalid_argument("invalid attention arguments");
 std::vector<float> scores(visible); for(size_t t=0;t<visible;t++) { float sum=0; for(size_t j=0;j<kd;j++) sum+=q[j]*keys[t*kd+j]; scores[t]=sum*scale; }
 softmax(scores.data(),scores.data(),visible); std::fill(out,out+vd,0.f); for(size_t t=0;t<visible;t++) for(size_t j=0;j<vd;j++) out[j]+=scores[t]*values[t*vd+j];
}
void route_experts(const float* logits,const float* bias,size_t count,size_t k,float scale,size_t* ids,float* weights) {
 if(!logits || !bias || !ids || !weights || !count || !k || k>count || !std::isfinite(scale) || scale<0) throw std::invalid_argument("invalid router arguments");
 std::vector<float> p(count); std::vector<size_t> order(count); std::iota(order.begin(),order.end(),0);
 for(size_t i=0;i<count;i++) { if(!std::isfinite(logits[i]) || !std::isfinite(bias[i])) throw std::invalid_argument("nonfinite router input"); p[i]=logits[i]>=0 ? 1.f/(1.f+std::exp(-logits[i])) : std::exp(logits[i])/(1.f+std::exp(logits[i])); }
 std::partial_sort(order.begin(),order.begin()+k,order.end(),[&](size_t a,size_t b){float x=p[a]+bias[a],y=p[b]+bias[b]; return x==y?a<b:x>y;});
 double sum=1e-20; for(size_t i=0;i<k;i++) sum+=p[order[i]]; for(size_t i=0;i<k;i++) { ids[i]=order[i]; weights[i]=float(scale*p[ids[i]]/sum); }
}

}
