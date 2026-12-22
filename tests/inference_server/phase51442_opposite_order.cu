#include "../../backend/platform/cuda/cuda_resource_use.cuh"
#include <cuda_runtime.h>
#include <atomic>
#include <thread>
#include <iostream>
using M=CudaAllocationLedger::AccessMode;
__global__ void read_pair(int* a,int* b,int* out){*out=*a+*b;}
int main(){int *a=nullptr,*b=nullptr,*x=nullptr,*y=nullptr,dev=0,one=1,two=2;cudaStream_t s1,s2;
 if(cudaMalloc(&a,4)||cudaMalloc(&b,4)||cudaMalloc(&x,4)||cudaMalloc(&y,4)||cudaGetDevice(&dev)||cudaMemcpy(a,&one,4,cudaMemcpyHostToDevice)||cudaMemcpy(b,&two,4,cudaMemcpyHostToDevice)||cudaStreamCreateWithFlags(&s1,cudaStreamNonBlocking)||cudaStreamCreateWithFlags(&s2,cudaStreamNonBlocking))return 1;
 CudaAllocationLedger l;uintptr_t owner=7;auto ai=l.register_allocation(reinterpret_cast<uintptr_t>(a),owner,dev,4,true),bi=l.register_allocation(reinterpret_cast<uintptr_t>(b),owner,dev,4,true);
 for(int i=0;i<20;++i){std::atomic<bool> go{false},ok{true};
 auto run=[&](bool reverse){cudaSetDevice(dev);while(!go.load())std::this_thread::yield();try{
  if(reverse){CudaResourceTransaction t(l,dev,s2,{{bi,owner,b,M::READ},{ai,owner,a,M::READ}});t.submit([&](CudaScopedGroupAccess& z){z.launch([&](void* const* p,cudaStream_t s){read_pair<<<1,1,0,s>>>(static_cast<int*>(p[0]),static_cast<int*>(p[1]),y);});});t.complete();}
  else{CudaResourceTransaction t(l,dev,s1,{{ai,owner,a,M::READ},{bi,owner,b,M::READ}});t.submit([&](CudaScopedGroupAccess& z){z.launch([&](void* const* p,cudaStream_t s){read_pair<<<1,1,0,s>>>(static_cast<int*>(p[0]),static_cast<int*>(p[1]),x);});});t.complete();}
 }catch(...){ok=false;}};
 std::thread t1(run,false),t2(run,true);go=true;t1.join();t2.join();int vx=0,vy=0;cudaMemcpy(&vx,x,4,cudaMemcpyDeviceToHost);cudaMemcpy(&vy,y,4,cudaMemcpyDeviceToHost);if(!ok||vx!=3||vy!=3)return 2;}
 if(!l.release(ai,owner,[&]{return cudaFree(a)==cudaSuccess;})||!l.release(bi,owner,[&]{return cudaFree(b)==cudaSuccess;}))return 3;
 cudaFree(x);cudaFree(y);cudaStreamDestroy(s1);cudaStreamDestroy(s2);std::cout<<"PASS 20 opposite-order read transactions across two streams\n";
}
