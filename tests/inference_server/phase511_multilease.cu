#define NEURX_TEST_LEGACY_LEDGER_APIS 1
#include "../../backend/platform/cuda/cuda_resource_use.cuh"
#include <cuda_runtime.h>
#include <atomic>
#include <cstdio>
#include <memory>
#include <thread>
static void ck(cudaError_t e){if(e!=cudaSuccess)throw std::runtime_error(cudaGetErrorString(e));}
struct Gate{std::atomic<bool> entered{false},release{false};};
static void CUDART_CB wait_gate(void* raw){auto*g=static_cast<Gate*>(raw);g->entered=true;while(!g->release.load())std::this_thread::yield();}
int main(){
 cudaStream_t a=nullptr,b=nullptr;ck(cudaStreamCreateWithFlags(&a,cudaStreamNonBlocking));ck(cudaStreamCreateWithFlags(&b,cudaStreamNonBlocking));
 int* ptr=nullptr;ck(cudaMalloc(&ptr,2*sizeof(int)));CudaAllocationLedger ledger;
 auto id=ledger.register_allocation(reinterpret_cast<uintptr_t>(ptr),9,0,2*sizeof(int),true);
 if(!id || ledger.begin_use(id,9,reinterpret_cast<uintptr_t>(a)) || ledger.completed(id,9)) return 4;
 try {
   CudaResourceUse first(ledger,id,9,ptr,0,a);
   CudaResourceUse second(ledger,id,9,ptr,0,b);
   Gate g;
   first.submit([](void*p,cudaStream_t s){ck(cudaMemsetAsync(p,0,sizeof(int),s));});
   second.submit([&](void*p,cudaStream_t s){ck(cudaLaunchHostFunc(s,wait_gate,&g));ck(cudaMemsetAsync(static_cast<int*>(p)+1,0,sizeof(int),s));});
   while(!g.entered.load())std::this_thread::yield();
   first.complete(); int frees=0;
   bool duplicate_rejected=false; try {first.complete();} catch(...) {duplicate_rejected=true;}
   if(!duplicate_rejected){g.release=true;return 7;}
   bool early=ledger.release(id,9,[&]{++frees;return cudaFree(ptr)==cudaSuccess;});
   if(early || frees){g.release=true;return 2;}
   std::puts("TRACE first lease completed; second pending; release denied");
   g.release=true;second.complete();
   if(!ledger.release(id,9,[&]{++frees;return cudaFree(ptr)==cudaSuccess;}) || frees!=1)return 3;
   std::puts("TRACE second lease completed; release allowed once");
 } catch(const std::exception&e){std::fprintf(stderr,"FAIL multiple leases: %s\n",e.what());return 1;}
 int* concurrent=nullptr;ck(cudaMalloc(&concurrent,2*sizeof(int)));
 auto cid=ledger.register_allocation(reinterpret_cast<uintptr_t>(concurrent),9,0,2*sizeof(int),true);
 {
   CudaResourceUse one(ledger,cid,9,concurrent,0,a),two(ledger,cid,9,concurrent,0,b);
   one.submit([](void*p,cudaStream_t s){ck(cudaMemsetAsync(p,0,sizeof(int),s));});
   two.submit([](void*p,cudaStream_t s){ck(cudaMemsetAsync(static_cast<int*>(p)+1,0,sizeof(int),s));});
   std::atomic<bool> go{false};bool ok1=false,ok2=false;
   std::thread t1([&]{ck(cudaSetDevice(0));while(!go.load()){}try{one.complete();ok1=true;}catch(...){}});
   std::thread t2([&]{ck(cudaSetDevice(0));while(!go.load()){}try{two.complete();ok2=true;}catch(...){}});
   go=true;t1.join();t2.join();
   if(!ok1 || !ok2 || !ledger.release(cid,9,[&]{return cudaFree(concurrent)==cudaSuccess;})) return 8;
   std::puts("TRACE concurrent lease completions permit release");
 }
 int* retained=nullptr;ck(cudaMalloc(&retained,sizeof(int)));
 auto blocked=ledger.register_allocation(reinterpret_cast<uintptr_t>(retained),9,0,sizeof(int),true);
 std::unique_ptr<CudaResourceUse> other;
 {
   CudaResourceUse abandoned(ledger,blocked,9,retained,0,a);
   other=std::make_unique<CudaResourceUse>(ledger,blocked,9,retained,0,b);
   abandoned.submit([](void*p,cudaStream_t s){ck(cudaMemsetAsync(p,0,sizeof(int),s));});
 }
 bool denied=false;
 try {other->submit([](void*p,cudaStream_t s){ck(cudaMemsetAsync(p,0,sizeof(int),s));});} catch(...) {denied=true;}
 if(!denied || ledger.state(blocked)!=CudaAllocationLedger::State::QUARANTINED || ledger.release(blocked,9,[&]{return cudaFree(retained)==cudaSuccess;})) return 5;
 ck(cudaDeviceSynchronize());
 cudaPointerAttributes attr{};
 if(cudaPointerGetAttributes(&attr,retained)!=cudaSuccess || attr.type!=cudaMemoryTypeDevice) return 6;
 other.reset();
 std::puts("TRACE abandoned lease quarantines allocation and denies other submissions");
 int* bad=nullptr;ck(cudaMalloc(&bad,sizeof(int)));
 auto bid=ledger.register_allocation(reinterpret_cast<uintptr_t>(bad),9,0,sizeof(int),true);
 {
   CudaResourceUse lease(ledger,bid,9,bad,0,a);
   try { lease.submit([](void*p,cudaStream_t s){ck(cudaMemsetAsync(p,0,sizeof(int),s));throw std::runtime_error("simulated submission failure");}); } catch(...) {}
   if(ledger.state(bid)!=CudaAllocationLedger::State::QUARANTINED) {std::fprintf(stderr,"FAIL caught submission error did not immediately quarantine\n");return 9;}
   bool completion_denied=false;try{lease.complete();}catch(...){completion_denied=true;}
   if(!completion_denied || ledger.release(bid,9,[&]{return cudaFree(bad)==cudaSuccess;}))return 10;
 }
 ck(cudaDeviceSynchronize());
 std::puts("TRACE submission exception immediately quarantines before lease destruction");
 ck(cudaStreamDestroy(a));ck(cudaStreamDestroy(b));
 std::puts("PASS independent CUDA consumer leases");
}
