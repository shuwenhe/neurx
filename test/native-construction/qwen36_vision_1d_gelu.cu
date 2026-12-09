#include "../../backend/platform/cuda/qwen35_vision_mlp.cu"
#include <cmath>
#include <cstdint>
#include <cstring>
#include <iostream>
#include <stdexcept>
#include <vector>
void ck(cudaError_t e){if(e!=cudaSuccess)throw std::runtime_error(cudaGetErrorString(e));}
float bf(float x){uint32_t u;std::memcpy(&u,&x,4);u+=0x7fff+((u>>16)&1);u&=0xffff0000u;std::memcpy(&x,&u,4);return x;}
int main(){std::vector<float>x={-20,-10,-5,-3,-2,-1,bf(-.1f),-0.f,0.f,bf(.1f),1,2,3,5,10,20},y(x.size());float*d;ck(cudaMalloc(&d,x.size()*4));ck(cudaMemcpy(d,x.data(),x.size()*4,cudaMemcpyHostToDevice));neurx::cuda::hybrid::gelu<<<1,32>>>(d,x.size());ck(cudaGetLastError());ck(cudaMemcpy(y.data(),d,y.size()*4,cudaMemcpyDeviceToHost));ck(cudaFree(d));size_t bad=0;for(size_t i=0;i<x.size();++i){double z=x[i],ref=.5*z*(1+std::tanh(std::sqrt(2/3.14159265358979323846)*(z+.044715*z*z*z)));double error=std::abs(double(y[i])-ref);double bound=std::abs(ref)/256.0+0.0000002;bool ok=std::isfinite(y[i])&&error<=bound;bad+=!ok;std::cout<<"input="<<x[i]<<" fp64="<<ref<<" cuda="<<y[i]<<" abs="<<error<<" bound="<<bound<<" status="<<(ok?"PASS":"FAIL")<<'\n';}bool properties=y[7]==0&&y[8]==0&&y[15]==20&&std::abs(y[0])<1e-6;std::cout<<"cases="<<x.size()<<" mismatch="<<bad<<" properties="<<properties<<'\n';return bad||!properties?1:0;}
