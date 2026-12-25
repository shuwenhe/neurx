#include "../../src/runtime/model/glm47/cpu_backend.h"
#include <array>
#include <cmath>
#include <iostream>
#include <stdexcept>
using namespace neurx::glm47;
static void close(float a,float b) { if(std::abs(a-b)>1e-5f) throw std::runtime_error("numerical mismatch"); }
int main() {
 try {
  std::array<unsigned char,22> q5{}; q5[1]=0x3c; for(int i=0;i<16;i++) q5[6+i]=static_cast<unsigned char>((15-i)<<4|i); q5[2]=0x55; q5[3]=0xaa; q5[4]=0x55; q5[5]=0xaa;
  float o[256]; decode_q5_0(q5.data(),o);
  for(int i=0;i<32;i++) { int nib=i<16?i:31-i; int bit=(q5[2+i/8]>>(i%8))&1; close(o[i],float(nib+16*bit-16)); }
  std::array<unsigned char,210> q6{}; q6[209]=0x3c;
  for(int i=0;i<16;i++) q6[192+i]=static_cast<unsigned char>(i-8);
  // Encode each logical code i%64 using the four independent bit planes.
  for(int half=0;half<2;half++) for(int j=0;j<32;j++) {
   int code[4]; for(int k=0;k<4;k++) code[k]=(half*128+j+k*32)%64;
   q6[half*64+j]=(code[0]&15)|((code[2]&15)<<4);
   q6[half*64+j+32]=(code[1]&15)|((code[3]&15)<<4);
   q6[128+half*32+j]=(code[0]>>4)|((code[1]>>4)<<2)|((code[2]>>4)<<4)|((code[3]>>4)<<6);
  }
  decode_q6_k(q6.data(),o); for(int i=0;i<256;i++) close(o[i],float((i%64-32)*(i/16-8)));
  float input[]={1,2,3,4}, weight[]={1,1,1,1}, norm[4]; rms_norm(input,weight,norm,4,0); for(int i=0;i<4;i++) close(norm[i],input[i]/std::sqrt(7.5f));
  float logits[]={1000,1001,999}, probs[3]; softmax(logits,probs,3); close(probs[0]+probs[1]+probs[2],1); close(probs[1]/probs[0],std::exp(1.0f));
  float x[32]; for(float &v:x)v=1; float y[2]; std::array<unsigned char,44> mat{}; for(int i=0;i<2;i++) std::copy(q5.begin(),q5.end(),mat.begin()+i*22); quant_matvec(6,mat.data(),mat.size(),2,32,x,y); float sum=0; decode_q5_0(q5.data(),o); for(int i=0;i<32;i++)sum+=o[i]; close(y[0],sum); close(y[1],sum);
  std::cout<<"PASS Q5_0 Q6_K RMSNorm softmax quantized matvec\n";
 } catch(const std::exception& e) { std::cerr<<e.what()<<'\n'; return 1; }
}
