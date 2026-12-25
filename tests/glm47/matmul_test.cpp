#include "../../src/runtime/model/glm47/cpu_backend.h"
#include <cmath>
#include <array>
#include <iostream>
int main(){float w[]={1,2,3,4,5,6},x[]={1,0,-1,2,1,0},out[4]; neurx::glm47::quant_matmul(0,reinterpret_cast<const unsigned char*>(w),sizeof(w),2,3,x,2,out); float ref[]={-2,-2,4,13}; for(int i=0;i<4;i++)if(std::abs(out[i]-ref[i])>1e-6)return 1; std::array<unsigned char,288> q{}; for(int r=0;r<2;r++){ auto p=q.data()+144*r; p[1]=0x3c; for(int i=0;i<4;i++){p[4+i]=1;p[12+i]=1;} for(int i=0;i<128;i++)p[16+i]=r?0x22:0x11; } float in[512]; for(float& v:in)v=1; float qo[4]; neurx::glm47::quant_matmul(12,q.data(),q.size(),2,256,in,2,qo); for(int i=0;i<4;i++) if(qo[i]!=(i%2?512:256)) return 1; std::cout<<"PASS F32 and Q4_K batched matrix reference\n";}
