#include <cuda_runtime.h>
#include <cuda_bf16.h>
#include <cstdint>
#include <cstring>
#include <iostream>
#include <stdexcept>
#include <vector>
void ck(cudaError_t e){if(e!=cudaSuccess)throw std::runtime_error(cudaGetErrorString(e));}
__global__ void convert(const float* x,uint16_t* y,int n){int i=blockIdx.x*blockDim.x+threadIdx.x;if(i<n)y[i]=__bfloat16_as_ushort(__float2bfloat16_rn(x[i]));}
uint16_t cpu(uint32_t b){if((b&0x7f800000u)==0x7f800000u)return uint16_t(b>>16);return uint16_t((b+0x7fff+((b>>16)&1))>>16);}
int main(){std::vector<uint32_t> bits={0,0x80000000,0x3f808000,0x3f818000,0xbf808000,0xbf818000,0x00808000,0x007f8000,0x00008000,0x00018000,0x80008000,0x80018000,0x3f807fff,0x3f808001,0xbf807fff,0xbf808001};std::vector<float>x(bits.size());for(size_t i=0;i<x.size();++i)std::memcpy(&x[i],&bits[i],4);float* dx;uint16_t*dy;ck(cudaMalloc(&dx,x.size()*4));ck(cudaMalloc(&dy,x.size()*2));ck(cudaMemcpy(dx,x.data(),x.size()*4,cudaMemcpyHostToDevice));convert<<<1,32>>>(dx,dy,x.size());ck(cudaGetLastError());std::vector<uint16_t> y(x.size());ck(cudaMemcpy(y.data(),dy,y.size()*2,cudaMemcpyDeviceToHost));ck(cudaFree(dx));ck(cudaFree(dy));int bad=0;for(size_t i=0;i<x.size();++i){auto c=cpu(bits[i]);bad+=c!=y[i];std::cout<<std::hex<<"input=0x"<<bits[i]<<" cpu=0x"<<c<<" gpu=0x"<<y[i]<<std::dec<<'\n';}std::cout<<"cases="<<x.size()<<" mismatches="<<bad<<'\n';return bad?1:0;}
