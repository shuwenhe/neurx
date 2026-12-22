#include "../../backend/platform/cuda/hybrid_attention_cuda.h"
#include "../../backend/platform/cuda/cuda_resource_use.cuh"
#include <cuda.h>
#include <cuda_runtime.h>
#include <atomic>
#include <chrono>
#include <condition_variable>
#include <mutex>
#include <thread>
#include <iostream>
#include <vector>
using namespace neurx::cuda::hybrid;
using M=CudaAllocationLedger::AccessMode;
namespace neurx::cuda::hybrid {bool neurx_test_attention_reset_entered(); void neurx_test_attention_reset_clear(); void* neurx_test_last_attention_keys(); uintptr_t neurx_test_last_attention_owner();}
static void ck(cudaError_t e){if(e!=cudaSuccess)throw std::runtime_error(cudaGetErrorString(e));}
__global__ void read_key(float* p,float* out){*out=*p;}
__global__ void write_key(float* p){*p=0.25f;}
int main(){
 try{
  AttentionConfig c{4,1,1,4,4,8,2,10000.,1e-5,false,1,1};
  AttentionWeights w{std::vector<float>(32,.1f),std::vector<float>(16,.1f),std::vector<float>(16,.1f),std::vector<float>(16,.1f),std::vector<float>(4,1.f),std::vector<float>(4,1.f)};
  bool writer=false;
  FullAttentionSession session(c,w,1ULL<<20,0);session.forward(std::vector<float>(4,.1f),0);
  auto* keys=static_cast<float*>(neurx_test_last_attention_keys());auto owner=neurx_test_last_attention_owner();auto& l=cuda_allocation_ledger();auto id=l.last_for_address((uintptr_t)keys);
  int dev=0;ck(cudaGetDevice(&dev));float* out=nullptr;ck(cudaMalloc(&out,sizeof(float)));cudaStream_t stream;ck(cudaStreamCreateWithFlags(&stream,cudaStreamNonBlocking));
  int *gate=nullptr,*dg=nullptr;ck(cudaHostAlloc(&gate,4,cudaHostAllocMapped));*gate=0;ck(cudaHostGetDevicePointer(&dg,gate,0));
  cudaStream_t stream2;ck(cudaStreamCreateWithFlags(&stream2,cudaStreamNonBlocking));
  int *gate2=nullptr,*dg2=nullptr;ck(cudaHostAlloc(&gate2,4,cudaHostAllocMapped));*gate2=0;ck(cudaHostGetDevicePointer(&dg2,gate2,0));
  float* out2=nullptr;ck(cudaMalloc(&out2,sizeof(float)));cudaEvent_t started2;ck(cudaEventCreateWithFlags(&started2,cudaEventDisableTiming));
  read_key<<<1,1,0,stream>>>(keys,out);write_key<<<1,1,0,stream>>>(keys);ck(cudaStreamSynchronize(stream));
  cudaEvent_t started;ck(cudaEventCreateWithFlags(&started,cudaEventDisableTiming));neurx_test_attention_reset_clear();
  CudaResourceUse reader(l,id,owner,keys,dev,stream,false,writer?M::WRITE:M::READ);
  reader.submit_scoped([&](CudaScopedAccess& x){x.launch([&](void* p,cudaStream_t st){ck(cudaEventRecord(started,st));if(cuStreamWaitValue32((CUstream)st,(CUdeviceptr)dg,1,CU_STREAM_WAIT_VALUE_EQ)!=CUDA_SUCCESS)throw std::runtime_error("gate");if(writer)write_key<<<1,1,0,st>>>((float*)p);else read_key<<<1,1,0,st>>>((float*)p,out);ck(cudaGetLastError());});});reader.record();
  auto start_deadline=std::chrono::steady_clock::now()+std::chrono::seconds(5);cudaError_t started_status;while((started_status=cudaEventQuery(started))==cudaErrorNotReady && std::chrono::steady_clock::now()<start_deadline)std::this_thread::yield();if(started_status!=cudaSuccess)throw std::runtime_error("device did not reach gate");
  CudaResourceUse reader2(l,id,owner,keys,dev,stream2,false,M::READ);
  reader2.submit_scoped([&](CudaScopedAccess& x){x.launch([&](void* p,cudaStream_t st){ck(cudaEventRecord(started2,st));if(cuStreamWaitValue32((CUstream)st,(CUdeviceptr)dg2,1,CU_STREAM_WAIT_VALUE_EQ)!=CUDA_SUCCESS)throw std::runtime_error("second gate");read_key<<<1,1,0,st>>>((float*)p,out2);ck(cudaGetLastError());});});reader2.record();
  auto deadline2=std::chrono::steady_clock::now()+std::chrono::seconds(5);cudaError_t status2;while((status2=cudaEventQuery(started2))==cudaErrorNotReady&&std::chrono::steady_clock::now()<deadline2)std::this_thread::yield();
  if(status2!=cudaSuccess||cudaStreamQuery(stream)!=cudaErrorNotReady||cudaStreamQuery(stream2)!=cudaErrorNotReady)throw std::runtime_error("two readers not pending");
  std::mutex m;std::condition_variable cv;bool entered=false,done=false,ok=false;
  std::thread worker([&]{{std::lock_guard<std::mutex> lock(m);entered=true;}cv.notify_all();try{session.reset();ok=true;}catch(...){} {std::lock_guard<std::mutex> lock(m);done=true;}cv.notify_all();});
  auto deadline=std::chrono::steady_clock::now()+std::chrono::seconds(5);
  while(!neurx_test_attention_reset_entered() && std::chrono::steady_clock::now()<deadline)std::this_thread::yield();
  bool transitioned=neurx_test_attention_reset_entered();
  bool pending=cudaStreamQuery(stream)==cudaErrorNotReady;
  if(!transitioned||!pending){__atomic_store_n(gate,1,__ATOMIC_SEQ_CST);worker.join();throw std::runtime_error("reset transition not observed with GPU pending");}

  if(l.last_for_address(reinterpret_cast<uintptr_t>(keys))!=id){__atomic_store_n(gate,1,__ATOMIC_SEQ_CST);__atomic_store_n(gate2,1,__ATOMIC_SEQ_CST);worker.join();throw std::runtime_error("cache generation changed while GPU work pending");}
  cudaPointerAttributes a{};auto attr_status=cudaPointerGetAttributes(&a,keys);if(attr_status!=cudaSuccess||a.type!=cudaMemoryTypeDevice){__atomic_store_n(gate,1,__ATOMIC_SEQ_CST);worker.join();throw std::runtime_error("keys freed while pending");}
  __atomic_store_n(gate,1,__ATOMIC_SEQ_CST);reader.complete();
  bool second_pending=cudaStreamQuery(stream2)==cudaErrorNotReady;bool reset_done;{std::lock_guard<std::mutex> lock(m);reset_done=done;}
  __atomic_store_n(gate2,1,__ATOMIC_SEQ_CST);worker.join();
  if(!second_pending||reset_done)throw std::runtime_error("reset completed before second consumer");
  reader2.complete();if(!ok||session.length()!=0)throw std::runtime_error("reset failed after completion");session.forward(std::vector<float>(4,.1f),0);ck(cudaEventDestroy(started));ck(cudaEventDestroy(started2));ck(cudaStreamDestroy(stream));ck(cudaStreamDestroy(stream2));ck(cudaFree(out));ck(cudaFree(out2));ck(cudaFreeHost(gate));ck(cudaFreeHost(gate2));
  std::cout<<"PASS reset waited for two started streams; one completed while second remained pending; cache reused\n";
 }catch(const std::exception& e){std::cerr<<"FAIL "<<e.what()<<"\n";return 1;}
}
