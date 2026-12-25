#include "q4k.h"
#include <array>
#include <cmath>
#if (defined(__x86_64__) || defined(__i386__)) && (defined(__GNUC__) || defined(__clang__))
#define NEURX_Q4K_X86_SIMD 1
#include <immintrin.h>
#endif
#include <limits>
#include <stdexcept>
namespace neurx::glm47 {
namespace {
float half(const uint8_t* p) {
 unsigned h=unsigned(p[0])|(unsigned(p[1])<<8), e=(h>>10)&31, m=h&1023;
 float x;
 if(e==0) x=std::ldexp(float(m),-24);
 else if(e==31) x=m?std::numeric_limits<float>::quiet_NaN():std::numeric_limits<float>::infinity();
 else x=std::ldexp(float(1024+m),int(e)-25);
 return h&0x8000 ? -x : x;
}

#if defined(NEURX_Q4K_X86_SIMD)
__attribute__((target("avx2,fma")))
float q4_k_block_dot_avx2(const uint8_t* b, const float* x) {
 const float d=half(b), dmin=half(b+2);
 const uint8_t* s=b+4;
 const uint8_t* q=b+16;
 __m256 sum[8];
 for(unsigned lane=0;lane<8;++lane) sum[lane]=_mm256_setzero_ps();
 for(unsigned group=0;group<8;++group) {
  unsigned scale, minimum;
  if(group<4) { scale=s[group]&63; minimum=s[group+4]&63; }
  else { scale=(s[group+4]&15)|((s[group-4]>>6)<<4); minimum=(s[group+4]>>4)|((s[group]>>6)<<4); }
  const __m256 dscale=_mm256_set1_ps(d*float(scale));
  const __m256 dm=_mm256_set1_ps(dmin*float(minimum));
  const unsigned base=group*32;
  for(unsigned lane=0;lane<4;++lane) {
   const unsigned packed=(group/2)*32+lane*8;
   const unsigned xbase=base+lane*8;
   const unsigned shift=(group&1)?4:0;
   const unsigned char* p=q+packed;
   const __m256i codes=_mm256_setr_epi32(
       (unsigned(p[0])>>shift)&15,
       (unsigned(p[1])>>shift)&15,
       (unsigned(p[2])>>shift)&15,
       (unsigned(p[3])>>shift)&15,
       (unsigned(p[4])>>shift)&15,
       (unsigned(p[5])>>shift)&15,
       (unsigned(p[6])>>shift)&15,
       (unsigned(p[7])>>shift)&15);
   const __m256 weights=_mm256_sub_ps(_mm256_mul_ps(_mm256_cvtepi32_ps(codes),dscale),dm);
   sum[lane]=_mm256_fmadd_ps(weights,_mm256_loadu_ps(x+xbase),sum[lane]);
  }
 }
 __m256 result=_mm256_setzero_ps();
 for(unsigned lane=0;lane<8;++lane) result=_mm256_add_ps(result,sum[lane]);
 std::array<float,8> lanes;
 _mm256_storeu_ps(lanes.data(),result);
 return lanes[0]+lanes[1]+lanes[2]+lanes[3]+lanes[4]+lanes[5]+lanes[6]+lanes[7];
}
#endif

float q4_k_block_dot_scalar(const uint8_t* b, const float* x) {
 const float d=half(b), dmin=half(b+2);
 const uint8_t* s=b+4;
 const uint8_t* q=b+16;
 float sum=0;
 for(unsigned group=0;group<8;++group) {
  unsigned scale, minimum;
  if(group<4) { scale=s[group]&63; minimum=s[group+4]&63; }
  else { scale=(s[group+4]&15)|((s[group-4]>>6)<<4); minimum=(s[group+4]>>4)|((s[group]>>6)<<4); }
  for(unsigned i=0;i<32;++i) {
   const unsigned byte=q[(group/2)*32+i];
   const unsigned v=(group&1)?byte>>4:byte&15;
   sum+=(d*float(scale)*float(v)-dmin*float(minimum))*x[group*32+i];
  }
 }
 return sum;
}

float q4_k_block_dot(const uint8_t* b, const float* x) {
#if defined(NEURX_Q4K_X86_SIMD)
 static const bool avx2=[] {
  __builtin_cpu_init();
  return __builtin_cpu_supports("avx2") && __builtin_cpu_supports("fma");
 }();
 if(avx2) return q4_k_block_dot_avx2(b,x);
#endif
 return q4_k_block_dot_scalar(b,x);
}
}
void decode_q4_k(const uint8_t* b,float* out) {
 const float d=half(b), dmin=half(b+2); const uint8_t* s=b+4; const uint8_t* q=b+16;
 for(unsigned group=0;group<8;++group) {
  unsigned scale, minimum;
  if(group<4) { scale=s[group]&63; minimum=s[group+4]&63; }
  else { scale=(s[group+4]&15)|((s[group-4]>>6)<<4); minimum=(s[group+4]>>4)|((s[group]>>6)<<4); }
  for(unsigned i=0;i<32;++i) { unsigned byte=q[(group/2)*32+i]; unsigned v=(group&1)?byte>>4:byte&15; out[group*32+i]=d*float(scale)*float(v)-dmin*float(minimum); }
 }
}
float q4_k_dot(const uint8_t* blocks, const float* x, size_t count) {
 if (!blocks || !x || count%256) throw std::invalid_argument("invalid Q4_K dot input");
 float sum=0;
 for(size_t i=0;i<count;i+=256)
  sum+=q4_k_block_dot(blocks+(i/256)*144,x+i);
 return sum;
}

}
