#define NEURX_TEST_LEGACY_LEDGER_APIS 1
#include "../../src/serving/native/resource_ledger.h"
#include <cuda_runtime.h>
#include <atomic>
#include <cstdio>
#include <stdexcept>
#include <thread>
static void ck(cudaError_t e) { if(e!=cudaSuccess) throw std::runtime_error(cudaGetErrorString(e)); }
__global__ void write_value(int* p, int index, int value) { p[index]=value; }
struct Gate { std::atomic<bool> entered{false}, proceed{false}; };
static void CUDART_CB gate(void* p) {
  auto* g=static_cast<Gate*>(p); g->entered.store(true);
  while (!g->proceed.load()) std::this_thread::yield();
}
int main() {
  cudaStream_t alloc=nullptr,a=nullptr,b=nullptr; cudaEvent_t ready=nullptr,ea=nullptr,eb=nullptr;
  ck(cudaStreamCreateWithFlags(&alloc,cudaStreamNonBlocking)); ck(cudaStreamCreateWithFlags(&a,cudaStreamNonBlocking)); ck(cudaStreamCreateWithFlags(&b,cudaStreamNonBlocking));
  ck(cudaEventCreateWithFlags(&ready,cudaEventDisableTiming)); ck(cudaEventCreateWithFlags(&ea,cudaEventDisableTiming)); ck(cudaEventCreateWithFlags(&eb,cudaEventDisableTiming));
  int* p=nullptr; ck(cudaMallocAsync(&p,2*sizeof(int),alloc)); ck(cudaEventRecord(ready,alloc));
  CudaAllocationLedger l; auto id=l.register_allocation(reinterpret_cast<uintptr_t>(p),1,0,2*sizeof(int));
  if(!id || !l.begin_use(id,1,reinterpret_cast<uintptr_t>(a)) || !l.add_consumer(id,1,reinterpret_cast<uintptr_t>(b))) return 1;
  ck(cudaStreamWaitEvent(a,ready,0)); ck(cudaStreamWaitEvent(b,ready,0));
  write_value<<<1,1,0,a>>>(p,0,1); ck(cudaGetLastError()); ck(cudaEventRecord(ea,a));
  Gate g; ck(cudaLaunchHostFunc(b,gate,&g)); write_value<<<1,1,0,b>>>(p,1,2); ck(cudaGetLastError()); ck(cudaEventRecord(eb,b));
  if (!l.record_consumer_event(id,1,reinterpret_cast<uintptr_t>(a),reinterpret_cast<uintptr_t>(ea)) ||
      !l.record_consumer_event(id,1,reinterpret_cast<uintptr_t>(b),reinterpret_cast<uintptr_t>(eb)) || !l.seal_consumers(id,1)) return 2;
  ck(cudaEventSynchronize(ea)); while(!g.entered.load()) std::this_thread::yield();
  if(cudaEventQuery(eb)!=cudaErrorNotReady) { g.proceed=true; return 3; }
  if(!l.consumer_completed(id,1,reinterpret_cast<uintptr_t>(a),reinterpret_cast<uintptr_t>(ea))) {g.proceed=true;return 4;}
  int frees=0;
  if(l.release(id,1,[&]{++frees;return cudaFree(p)==cudaSuccess;}) || frees) {g.proceed=true;return 5;}
  std::puts("TRACE consumer A complete, consumer B pending, release denied");
  g.proceed=true; ck(cudaEventSynchronize(eb));
  int values[2]={0,0}; ck(cudaMemcpy(values,p,sizeof(values),cudaMemcpyDeviceToHost));
  if(values[0]!=1 || values[1]!=2) return 12;
  if(!l.consumer_completed(id,1,reinterpret_cast<uintptr_t>(b),reinterpret_cast<uintptr_t>(eb))) return 6;
  if(!l.release(id,1,[&]{++frees;return cudaFree(p)==cudaSuccess;}) || frees!=1) return 7;
  std::puts("TRACE consumer B complete, release allowed once");
  ck(cudaEventDestroy(ea)); ck(cudaEventDestroy(eb)); ck(cudaEventDestroy(ready));
  ck(cudaStreamDestroy(a)); ck(cudaStreamDestroy(b)); ck(cudaStreamDestroy(alloc));
  cudaStream_t pending_stream=nullptr; cudaEvent_t pending_event=nullptr;
  ck(cudaStreamCreateWithFlags(&pending_stream,cudaStreamNonBlocking));
  ck(cudaEventCreateWithFlags(&pending_event,cudaEventDisableTiming));
  int* retained=nullptr; ck(cudaMalloc(&retained,sizeof(int)));
  auto pending=l.register_allocation(reinterpret_cast<uintptr_t>(retained),2,0,sizeof(int));
  if(!pending || !l.begin_use(pending,2,reinterpret_cast<uintptr_t>(pending_stream))) return 8;
  Gate cancel_gate; ck(cudaLaunchHostFunc(pending_stream,gate,&cancel_gate));
  write_value<<<1,1,0,pending_stream>>>(retained,0,7); ck(cudaGetLastError()); ck(cudaEventRecord(pending_event,pending_stream));
  if(!l.record_consumer_event(pending,2,reinterpret_cast<uintptr_t>(pending_stream),reinterpret_cast<uintptr_t>(pending_event)) || !l.seal_consumers(pending,2)) {cancel_gate.proceed=true;return 9;}
  while(!cancel_gate.entered.load()) std::this_thread::yield();
  if(cudaEventQuery(pending_event)!=cudaErrorNotReady || !l.quarantine(pending,2,"simulated cancellation") ||
     l.release(pending,2,[&]{++frees;return cudaFree(retained)==cudaSuccess;})) {cancel_gate.proceed=true;return 10;}
  std::puts("TRACE simulated cancellation while consumer pending, release denied");
  cancel_gate.proceed=true; ck(cudaEventSynchronize(pending_event));
  cudaPointerAttributes attr{};
  if(cudaPointerGetAttributes(&attr,retained)!=cudaSuccess || attr.type!=cudaMemoryTypeDevice ||
     l.release(pending,2,[&]{++frees;return cudaFree(retained)==cudaSuccess;})) return 11;
  ck(cudaEventDestroy(pending_event)); ck(cudaStreamDestroy(pending_stream));
  std::puts("TRACE quarantined allocation retained after consumer completion");
  std::puts("PASS CUDA async allocation and two consuming streams");
}
