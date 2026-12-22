#include "../../backend/platform/cuda/cuda_resource_use.cuh"
#include <cuda_runtime.h>
#include <chrono>
#include <condition_variable>
#include <mutex>
#include <iostream>
#include <stdexcept>
struct Gate {std::mutex mu;std::condition_variable cv;bool entered=false,open=false,timed_out=false;};
static void CUDART_CB hold(void* p){auto& g=*static_cast<Gate*>(p);std::unique_lock<std::mutex> lock(g.mu);g.entered=true;g.cv.notify_all();if(!g.cv.wait_for(lock,std::chrono::seconds(8),[&]{return g.open;}))g.timed_out=true;}
struct Unblock {Gate& g;~Unblock(){std::lock_guard<std::mutex> lock(g.mu);g.open=true;g.cv.notify_all();}};
int main(){
 int* p=nullptr,dev=0;cudaStream_t a,b;if(cudaMalloc(&p,8)||cudaGetDevice(&dev)||cudaStreamCreateWithFlags(&a,cudaStreamNonBlocking)||cudaStreamCreateWithFlags(&b,cudaStreamNonBlocking))return 1;
 CudaAllocationLedger ledger;uintptr_t owner=9;auto id=ledger.register_allocation(reinterpret_cast<uintptr_t>(p),owner,dev,8,true);
 Gate g;Unblock safety{g};CudaResourceUse first(ledger,id,owner,p,dev,a),second(ledger,id,owner,p,dev,b);
 first.submit_scoped([](CudaScopedAccess& x){x.launch([](void* q,cudaStream_t s){if(cudaMemsetAsync(q,0,4,s))throw std::runtime_error("memset");});});
 second.submit_scoped([&](CudaScopedAccess& x){x.launch([&](void* q,cudaStream_t s){if(cudaLaunchHostFunc(s,hold,&g)||cudaMemsetAsync(static_cast<int*>(q)+1,0,4,s))throw std::runtime_error("submission");});});
 {std::unique_lock<std::mutex> lock(g.mu);if(!g.cv.wait_for(lock,std::chrono::seconds(5),[&]{return g.entered;}))return 2;}
 if(cudaStreamQuery(b)!=cudaErrorNotReady)return 3;
 first.complete();
 if(ledger.release(id,owner,[&]{return cudaFree(p)==cudaSuccess;}))return 4;
 cudaPointerAttributes attr{};if(cudaPointerGetAttributes(&attr,p)!=cudaSuccess||attr.type!=cudaMemoryTypeDevice)return 5;
 {std::lock_guard<std::mutex> lock(g.mu);if(g.timed_out)return 6;g.open=true;g.cv.notify_all();}
 second.complete();if(!ledger.release(id,owner,[&]{return cudaFree(p)==cudaSuccess;}))return 7;
 cudaStreamDestroy(a);cudaStreamDestroy(b);std::cout<<"PASS gated pending consumer retains actual allocation until completion\n";
}
