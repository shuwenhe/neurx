#include <cublas_v2.h>
#include <cuda_runtime.h>
#include <fstream>
#include <sstream>
#include <string>
#include <vector>
#include <iostream>
#include <iomanip>
#include <stdexcept>
#include <cstring>
void ck(cudaError_t e){if(e!=cudaSuccess)throw std::runtime_error(cudaGetErrorString(e));}void cb(cublasStatus_t e){if(e!=CUBLAS_STATUS_SUCCESS)throw std::runtime_error("cublas failure");}
int main(int argc,char**argv){if(argc!=2)return 2;std::ifstream f(argv[1]);std::string line;std::getline(f,line);std::vector<float>a,b,w;while(std::getline(f,line)){std::stringstream s(line);std::string z;std::getline(s,z,',');std::getline(s,z,',');a.push_back(std::stof(z));std::getline(s,z,',');b.push_back(std::stof(z));std::getline(s,z,',');w.push_back(std::stof(z));}if(w.size()!=4304)return 1;float *dw,*dx,*dy;ck(cudaMalloc(&dw,w.size()*4));ck(cudaMalloc(&dx,w.size()*4));ck(cudaMalloc(&dy,4));ck(cudaMemcpy(dw,w.data(),w.size()*4,cudaMemcpyHostToDevice));cublasHandle_t c;cb(cublasCreate(&c));cb(cublasSetMathMode(c,CUBLAS_PEDANTIC_MATH));float one=1,zero=0;for(int i=0;i<2;i++){auto&x=i?b:a;ck(cudaMemcpy(dx,x.data(),x.size()*4,cudaMemcpyHostToDevice));cb(cublasSgemm(c,CUBLAS_OP_T,CUBLAS_OP_N,1,1,int(w.size()),&one,dw,int(w.size()),dx,int(w.size()),&zero,dy,1));float y;ck(cudaMemcpy(&y,dy,4,cudaMemcpyDeviceToHost));uint32_t bits;memcpy(&bits,&y,4);std::cout<<"input="<<(i?"gpu":"cpu")<<" cublas_fp32_pre_bias="<<std::setprecision(12)<<y<<" bits=0x"<<std::hex<<bits<<std::dec<<"\n";}cublasDestroy(c);cudaFree(dw);cudaFree(dx);cudaFree(dy);}
