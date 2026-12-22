#include "../../backend/platform/cuda/cuda_resource_use.cuh"
#include <cuda.h>
#include <cuda_runtime.h>
#include <chrono>
#include <condition_variable>
#include <mutex>
#include <thread>
#include <iostream>
#include <stdexcept>
using M=CudaAllocationLedger::AccessMode;
static void ck(cudaError_t e){if(e!=cudaSuccess)throw std::runtime_error(cudaGetErrorString(e));}
static void dc(CUresult r){if(r!=CUDA_SUCCESS){const char* t=nullptr;cuGetErrorString(r,&t);throw std::runtime_error(t?t:"driver error");}}
__global__ void set_value(int* p){*p=41;}
__global__ void add_value(int* a,int* b){*b=*a+1;}
int main(){
 int *a=nullptr,*b=nullptr,*gate=nullptr,*gate_device=nullptr,dev=0; cudaStream_t producer=nullptr,consumer=nullptr; cudaEvent_t started=nullptr;
 try {
 ck(cudaFree(nullptr)); ck(cudaGetDevice(&dev)); ck(cudaMalloc(&a,4)); ck(cudaMalloc(&b,4));
 ck(cudaHostAlloc(&gate,4,cudaHostAllocMapped)); *gate=0; ck(cudaHostGetDevicePointer(&gate_device,gate,0));
 ck(cudaStreamCreateWithFlags(&producer,cudaStreamNonBlocking)); ck(cudaStreamCreateWithFlags(&consumer,cudaStreamNonBlocking)); ck(cudaEventCreateWithFlags(&started,cudaEventDisableTiming));
 set_value<<<1,1>>>(a); add_value<<<1,1>>>(a,b); ck(cudaGetLastError()); ck(cudaDeviceSynchronize()); ck(cudaMemset(a,0,4)); ck(cudaMemset(b,0,4));
 CudaAllocationLedger ledger; uintptr_t owner=71; auto ai=ledger.register_allocation((uintptr_t)a,owner,dev,4,true),bi=ledger.register_allocation((uintptr_t)b,owner,dev,4,true);
 std::mutex mu; std::condition_variable cv; bool done=false,watchdog=false;
 std::thread guard([&]{std::unique_lock<std::mutex> lock(mu);if(!cv.wait_for(lock,std::chrono::seconds(10),[&]{return done;})){watchdog=true;__atomic_store_n(gate,1,__ATOMIC_SEQ_CST);}});
 struct Guard {std::thread& thread;std::mutex& mu;std::condition_variable& cv;bool& done;int* gate;~Guard(){{std::lock_guard<std::mutex> lock(mu);done=true;__atomic_store_n(gate,1,__ATOMIC_SEQ_CST);}cv.notify_all();thread.join();}} cleanup{guard,mu,cv,done,gate};
 auto stamp=[](const char* label){std::cerr<<std::chrono::duration_cast<std::chrono::milliseconds>(std::chrono::steady_clock::now().time_since_epoch()).count()<<" "<<label<<"\n"<<std::flush;};
 stamp("before writer creation"); CudaResourceUse writer(ledger,ai,owner,a,dev,producer,false,M::WRITE);
 stamp("before writer submit"); writer.submit_scoped([&](CudaScopedAccess& x){x.launch([&](void* p,cudaStream_t s){ck(cudaEventRecord(started,s));dc(cuStreamWaitValue32((CUstream)s,(CUdeviceptr)gate_device,1,CU_STREAM_WAIT_VALUE_EQ));set_value<<<1,1,0,s>>>((int*)p);ck(cudaGetLastError());});});stamp("after writer submit");writer.record();stamp("after writer record");
 auto deadline=std::chrono::steady_clock::now()+std::chrono::seconds(5); cudaError_t status;
 while((status=cudaEventQuery(started))==cudaErrorNotReady && std::chrono::steady_clock::now()<deadline)std::this_thread::yield();
 if(status!=cudaSuccess)throw std::runtime_error("producer did not reach device gate");
 stamp("producer start event observed"); if(cudaStreamQuery(producer)!=cudaErrorNotReady)throw std::runtime_error("producer not pending");
 stamp("before transaction constructor"); CudaResourceTransaction tx(ledger,dev,consumer,{{ai,owner,a,M::READ},{bi,owner,b,M::WRITE}});
 stamp("after transaction constructor"); tx.submit([](CudaScopedGroupAccess& x){x.launch([](void* const* p,cudaStream_t s){add_value<<<1,1,0,s>>>((int*)p[0],(int*)p[1]);ck(cudaGetLastError());});});
 stamp("after consumer submission"); if(cudaStreamQuery(consumer)!=cudaErrorNotReady)throw std::runtime_error("consumer completed before producer gate");
 if(ledger.release(ai,owner,[&]{return cudaFree(a)==cudaSuccess;})||ledger.release(bi,owner,[&]{return cudaFree(b)==cudaSuccess;}))throw std::runtime_error("early release accepted");
 cudaPointerAttributes attrs{};ck(cudaPointerGetAttributes(&attrs,a));if(attrs.type!=cudaMemoryTypeDevice)throw std::runtime_error("producer pointer not device memory");
 {std::lock_guard<std::mutex> lock(mu);if(watchdog)throw std::runtime_error("watchdog released gate prematurely");__atomic_store_n(gate,1,__ATOMIC_SEQ_CST);done=true;}cv.notify_all();
 tx.complete();writer.complete();int value=0;ck(cudaMemcpy(&value,b,4,cudaMemcpyDeviceToHost));if(value!=42)throw std::runtime_error("wrong consumer value");
 if(!ledger.release(ai,owner,[&]{return cudaFree(a)==cudaSuccess;})||!ledger.release(bi,owner,[&]{return cudaFree(b)==cudaSuccess;}))throw std::runtime_error("release denied after completion");
 std::cout<<"PASS producer reached device-side wait; both streams pending; early release denied; consumer observed 42 after gate; allocations released\n";
 }catch(const std::exception& e){std::cerr<<"FAIL "<<e.what()<<"\n";return 1;}
 ck(cudaEventDestroy(started));ck(cudaStreamDestroy(producer));ck(cudaStreamDestroy(consumer));ck(cudaFreeHost(gate));
}
