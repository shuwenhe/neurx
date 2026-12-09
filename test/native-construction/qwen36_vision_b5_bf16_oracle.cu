#include <cuda_runtime.h>
#include <cuda_bf16.h>
#include <cstdint>
#include <cstring>
#include <iostream>
#include <stdexcept>
#include <vector>
struct Case {const char* name;uint32_t input;uint16_t expected;bool nan;};
void ck(cudaError_t e){if(e!=cudaSuccess)throw std::runtime_error(cudaGetErrorString(e));}
__global__ void convert(const float* x,uint16_t* y,int n){int i=blockIdx.x*blockDim.x+threadIdx.x;if(i<n)y[i]=__bfloat16_as_ushort(__float2bfloat16_rn(x[i]));}
uint16_t cpu(uint32_t b){if((b&0x7f800000u)==0x7f800000u){if(b&0x007fffffu)return 0x7fc0;return b>>16;}return uint16_t((b+0x7fff+((b>>16)&1))>>16);}
bool isnan16(uint16_t x){return (x&0x7f80)==0x7f80&&(x&0x7f);}
int main(int argc,char** argv){bool negative=argc==2&&std::string(argv[1])=="--negative";if(argc>1&&!negative)return 2;const std::vector<Case> cases={{"pos_zero",0x00000000,0x0000,false},{"neg_zero",0x80000000,0x8000,false},{"pos_normal",0x3f800000,0x3f80,false},{"neg_normal",0xbf800000,0xbf80,false},{"pos_inf",0x7f800000,0x7f80,false},{"neg_inf",0xff800000,0xff80,false},{"nan",0x7fc12345,0x7fc0,true},{"subnormal",0x00010000,0x0001,false},{"min_normal",0x00800000,0x0080,false},{"max_finite",0x7f7f0000,0x7f7f,false},{"overflow_below",0x7f7f7fff,0x7f7f,false},{"overflow_mid",0x7f7f8000,0x7f80,false},{"pos_tie_even_down",0x3f808000,0x3f80,false},{"pos_tie_even_up",0x3f818000,0x3f82,false},{"neg_tie_even_down",0xbf808000,0xbf80,false},{"neg_tie_even_up",0xbf818000,0xbf82,false},{"below_mid",0x3f807fff,0x3f80,false},{"above_mid",0x3f808001,0x3f81,false},{"subnormal_tie_zero",0x00008000,0x0000,false},{"subnormal_tie_even",0x00018000,0x0002,false}};std::vector<float>x(cases.size());for(size_t i=0;i<x.size();++i)std::memcpy(&x[i],&cases[i].input,4);float*dx;uint16_t*dy;ck(cudaMalloc(&dx,x.size()*4));ck(cudaMalloc(&dy,x.size()*2));ck(cudaMemcpy(dx,x.data(),x.size()*4,cudaMemcpyHostToDevice));convert<<<1,32>>>(dx,dy,x.size());ck(cudaGetLastError());std::vector<uint16_t>y(x.size());ck(cudaMemcpy(y.data(),dy,y.size()*2,cudaMemcpyDeviceToHost));ck(cudaFree(dx));ck(cudaFree(dy));if(negative)y[2]^=1;int bad=0;for(size_t i=0;i<x.size();++i){auto c=cpu(cases[i].input),g=y[i];bool ok=cases[i].nan?(isnan16(c)&&isnan16(g)):(c==cases[i].expected&&g==cases[i].expected);bad+=!ok;std::cout<<cases[i].name<<" input=0x"<<std::hex<<cases[i].input<<" expected=0x"<<cases[i].expected<<" cpu=0x"<<c<<" gpu=0x"<<g<<std::dec<<" status="<<(ok?"PASS":"FAIL")<<'\n';}std::cout<<"cases="<<cases.size()<<" failures="<<bad<<'\n';return bad?1:0;}
