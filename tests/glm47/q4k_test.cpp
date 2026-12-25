#include "../../src/runtime/model/glm47/q4k.h"
#include <array>
#include <cmath>
#include <cstdint>
#include <iostream>
int main() {
 std::array<uint8_t,144> b{}; b[1]=0x3c; b[2]=0x00; b[3]=0x38; // d=1, dmin=.5
 // Eight independently selected 6-bit scale and minimum coefficients.
 const unsigned sc[8]={1,2,3,4,17,34,51,63}, mn[8]={4,3,2,1,63,51,34,17};
 for(unsigned i=0;i<4;i++) { b[4+i]=sc[i]|((sc[i+4]>>4)<<6); b[8+i]=mn[i]|((mn[i+4]>>4)<<6); b[12+i]=(sc[i+4]&15)|((mn[i+4]&15)<<4); }
 for(unsigned i=0;i<128;i++) b[16+i]=uint8_t((i%16)|(((15-i%16)&15)<<4));
 float out[256]; neurx::glm47::decode_q4_k(b.data(),out);
 float reference_dot=0;
 float x[256];
 for(unsigned i=0;i<256;i++) {x[i]=float((int(i%29)-14)*0.125f);reference_dot+=out[i]*x[i];}
 for(unsigned g=0;g<8;g++) for(unsigned i=0;i<32;i++) { unsigned q=(g%2)?15-(i%16):i%16; float expected=float(sc[g]*q)-0.5f*mn[g]; if(out[g*32+i]!=expected) { std::cerr<<"mismatch "<<g<<":"<<i<<"\n";return 1; } }
 const float dot=neurx::glm47::q4_k_dot(b.data(),x,256);
 if(std::abs(dot-reference_dot)>std::abs(reference_dot)*1e-6f+1e-5f) {std::cerr<<"dot mismatch "<<dot<<" != "<<reference_dot<<"\n";return 1;}
 std::cout<<"PASS 256 exact Q4_K values and scalar-compatible fused dot\n";
}
