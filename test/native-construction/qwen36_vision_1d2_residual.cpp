#include <cstdint>
#include <cstring>
#include <iostream>
#include <cmath>
struct Case{const char*name;float x,a;uint16_t expected;};
uint16_t round16(float x){uint32_t b;std::memcpy(&b,&x,4);b+=0x7fff+((b>>16)&1);return uint16_t(b>>16);}
int main(){Case cases[]={{"zero",0,0,0x0000},{"cancellation",1,-1,0x0000},{"negative_even_mid",-5.875f,0.359375f,0xc0b0},{"negative_odd_mid",-5.90625f,0.359375f,0xc0b2},{"positive_even_mid",5.875f,-0.359375f,0x40b0},{"positive_odd_mid",5.90625f,-0.359375f,0x40b2},{"small",0x1p-126f,0x1p-126f,0x0100},{"magnitude",128.f,0.25f,0x4300}};int fails=0;for(auto c:cases){auto got=round16(c.x+c.a);bool ok=got==c.expected;fails+=!ok;std::cout<<c.name<<" expected=0x"<<std::hex<<c.expected<<" actual=0x"<<got<<std::dec<<" status="<<(ok?"PASS":"FAIL")<<'\n';}std::cout<<"cases="<<sizeof(cases)/sizeof(cases[0])<<" failures="<<fails<<'\n';return fails?1:0;}
