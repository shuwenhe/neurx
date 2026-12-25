#include "../../src/runtime/model/glm47/q4k.h"
#include <array>
#include <cmath>
#include <iostream>
int main() {
 std::array<unsigned char,144> block{}; block[1]=0x3c; for(int i=0;i<4;i++) block[4+i]=1; for(int i=0;i<4;i++) block[12+i]=1;
 for(int i=0;i<128;i++) block[16+i]=0x21;
 float x[256]; for(int i=0;i<256;i++) x[i]=float((i%7)-3);
 double expected=0; for(int i=0;i<256;i++) expected+=double(i/32%2?2:1)*x[i];
 float actual=neurx::glm47::q4_k_dot(block.data(),x,256);
 if(std::abs(actual-expected)>1e-6) return 1;
 std::cout<<"PASS Q4_K dot product exact integer reference\n";
}
