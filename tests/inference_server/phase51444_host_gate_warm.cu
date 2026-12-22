#include "../../backend/platform/cuda/cuda_resource_use.cuh"
#include <cuda_runtime.h>
#include <chrono>
#include <condition_variable>
#include <mutex>
#include <iostream>
#include <stdexcept>
using M=CudaAllocationLedger::AccessMode;
struct Gate{std::mutex mu;std::condition_variable cv;bool entered=false,open=false,timed_out=false;};
static void CUDART_CB hold(void* p){auto& g=*static_cast<Gate*>(p);std::unique_lock<std::mutex> lk(g.mu);g.entered=true;g.cv.notify_all();if(!g.cv.wait_for(lk,std::chrono::seconds(8),[&]{return g.open;}))g.timed_out=true;}
struct Unblock{Gate& g;~Unblock(){std::lock_guard<std::mutex> lk(g.mu);g.open=true;g.cv.notify_all();}};
__global__ void set(int* p){*p=41;}
__global__ void add(int* a,int* b){*b=*a+1;}
int main(){
 int *a=nullptr,*b=nullptr,dev=0;cudaStream_t producer,consumer;
 if(cudaMalloc(&a,4)||cudaMalloc(&b,4)||cudaGetDevice(&dev)||cudaStreamCreateWithFlags(&producer,cudaStreamNonBlocking)||cudaStreamCreateWithFlags(&consumer,cudaStreamNonBlocking))return 1;
 CudaAllocationLedger l;uintptr_t owner=8;auto ai=l.register_allocation(reinterpret_cast<uintptr_t>(a),owner,dev,4,true),bi=l.register_allocation(reinterpret_cast<uintptr_t>(b),owner,dev,4,true);
 set<<<1,1>>>(a);add<<<1,1>>>(a,b);if(cudaDeviceSynchronize())return 9;
 Gate g;Unblock safe{g};CudaResourceUse writer(l,ai,owner,a,dev,producer,false,M::WRITE);
 std::cerr<<"before writer submit\n"<<std::flush; writer.submit_scoped([&](CudaScopedAccess& x){x.launch([&](void* q,cudaStream_t s){if(cudaLaunchHostFunc(s,hold,&g))throw std::runtime_error("gate");set<<<1,1,0,s>>>(static_cast<int*>(q));});});writer.record(); std::cerr<<"after writer record\n"<<std::flush;
 std::cerr<<"before transaction constructor\n"<<std::flush; CudaResourceTransaction tx(l,dev,consumer,{{ai,owner,a,M::READ},{bi,owner,b,M::WRITE}});
 std::cerr<<"after transaction constructor\n"<<std::flush; bool called=false;tx.submit([&](CudaScopedGroupAccess& x){called=true;x.launch([](void* const* p,cudaStream_t s){add<<<1,1,0,s>>>(static_cast<int*>(p[0]),static_cast<int*>(p[1]));});});
 std::cerr<<"after transaction submit\n"<<std::flush; {std::unique_lock<std::mutex> lk(g.mu);if(!g.cv.wait_for(lk,std::chrono::seconds(5),[&]{return g.entered;})||g.timed_out)return 2;}
 if(!called||cudaStreamQuery(consumer)!=cudaErrorNotReady||l.release(ai,owner,[&]{return cudaFree(a)==cudaSuccess;})||l.release(bi,owner,[&]{return cudaFree(b)==cudaSuccess;}))return 3;
 {std::lock_guard<std::mutex> lk(g.mu);if(g.timed_out)return 4;g.open=true;g.cv.notify_all();}
 tx.complete();writer.complete();int value=0;if(cudaMemcpy(&value,b,4,cudaMemcpyDeviceToHost)||value!=42)return 5;
 if(!l.release(ai,owner,[&]{return cudaFree(a)==cudaSuccess;})||!l.release(bi,owner,[&]{return cudaFree(b)==cudaSuccess;}))return 6;
 cudaStreamDestroy(producer);cudaStreamDestroy(consumer);std::cout<<"PASS pending producer orders grouped consumer and prevents early release\n";
}
