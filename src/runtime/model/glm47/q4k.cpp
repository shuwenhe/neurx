#include "q4k.h"
#include <cmath>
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
 float sum=0, values[256];
 for(size_t i=0;i<count;i+=256) { decode_q4_k(blocks+(i/256)*144,values); for(size_t j=0;j<256;++j) sum+=values[j]*x[i+j]; }
 return sum;
}

}
