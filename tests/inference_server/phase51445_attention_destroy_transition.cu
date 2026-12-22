#include "../../backend/platform/cuda/hybrid_attention_cuda.h"
#include "../../backend/platform/cuda/cuda_resource_use.cuh"
#include <cuda.h>
#include <cuda_runtime.h>
#include <atomic>
#include <memory>
#include <chrono>
#include <condition_variable>
#include <mutex>
#include <thread>
#include <iostream>
#include <vector>
using namespace neurx::cuda::hybrid;
using M=CudaAllocationLedger::AccessMode;
namespace neurx::cuda::hybrid {bool neurx_test_attention_destroy_entered(); void neurx_test_attention_destroy_clear(); void* neurx_test_last_attention_keys(); uintptr_t neurx_test_last_attention_owner();}
static void ck(cudaError_t e){if(e!=cudaSuccess)throw std::runtime_error(cudaGetErrorString(e));}
__global__ void read_key(float* p,float* out){*out=*p;}
__global__ void write_key(float* p){*p=0.25f;}
int main(){
 try{
  AttentionConfig c{4,1,1,4,4,8,2,10000.,1e-5,false,1,1};
  AttentionWeights w{std::vector<float>(32,.1f),std::vector<float>(16,.1f),std::vector<float>(16,.1f),std::vector<float>(16,.1f),std::vector<float>(4,1.f),std::vector<float>(4,1.f)};
  bool writer=std::getenv("NEURX_TEST_PENDING_WRITER")!=nullptr;
  auto session=std::make_unique<FullAttentionSession>(c,w,1ULL<<20,0);session->forward(std::vector<float>(4,.1f),0);
  auto* keys=static_cast<float*>(neurx_test_last_attention_keys());auto owner=neurx_test_last_attention_owner();auto& l=cuda_allocation_ledger();auto id=l.last_for_address((uintptr_t)keys);
  int dev=0;ck(cudaGetDevice(&dev));float* out=nullptr;ck(cudaMalloc(&out,sizeof(float)));cudaStream_t stream;ck(cudaStreamCreateWithFlags(&stream,cudaStreamNonBlocking));
  int *gate=nullptr,*dg=nullptr;ck(cudaHostAlloc(&gate,4,cudaHostAllocMapped));*gate=0;ck(cudaHostGetDevicePointer(&dg,gate,0));
  read_key<<<1,1,0,stream>>>(keys,out);write_key<<<1,1,0,stream>>>(keys);ck(cudaStreamSynchronize(stream));
  cudaEvent_t started;ck(cudaEventCreateWithFlags(&started,cudaEventDisableTiming));neurx_test_attention_destroy_clear();
  CudaResourceUse reader(l,id,owner,keys,dev,stream,false,writer?M::WRITE:M::READ);
  reader.submit_scoped([&](CudaScopedAccess& x){x.launch([&](void* p,cudaStream_t st){ck(cudaEventRecord(started,st));if(cuStreamWaitValue32((CUstream)st,(CUdeviceptr)dg,1,CU_STREAM_WAIT_VALUE_EQ)!=CUDA_SUCCESS)throw std::runtime_error("gate");if(writer)write_key<<<1,1,0,st>>>((float*)p);else read_key<<<1,1,0,st>>>((float*)p,out);ck(cudaGetLastError());});});reader.record();
  auto start_deadline=std::chrono::steady_clock::now()+std::chrono::seconds(5);cudaError_t started_status;while((started_status=cudaEventQuery(started))==cudaErrorNotReady && std::chrono::steady_clock::now()<start_deadline)std::this_thread::yield();if(started_status!=cudaSuccess)throw std::runtime_error("device did not reach gate");
  if(cudaStreamQuery(stream)!=cudaErrorNotReady)throw std::runtime_error("reader not pending");
  std::mutex m;std::condition_variable cv;bool entered=false,done=false,ok=false;
  std::thread worker([&]{{std::lock_guard<std::mutex> lock(m);entered=true;}cv.notify_all();try{session.reset();ok=true;}catch(...){} {std::lock_guard<std::mutex> lock(m);done=true;}cv.notify_all();});
  auto deadline=std::chrono::steady_clock::now()+std::chrono::seconds(5);
  while(!neurx_test_attention_destroy_entered() && std::chrono::steady_clock::now()<deadline)std::this_thread::yield();
  bool transitioned=neurx_test_attention_destroy_entered();
  bool pending=cudaStreamQuery(stream)==cudaErrorNotReady;
  if(!transitioned||!pending){__atomic_store_n(gate,1,__ATOMIC_SEQ_CST);worker.join();throw std::runtime_error("destructor entry not observed with GPU pending");}

  if(l.last_for_address(reinterpret_cast<uintptr_t>(keys))!=id){__atomic_store_n(gate,1,__ATOMIC_SEQ_CST);worker.join();throw std::runtime_error("cache generation changed while GPU work pending");}
  cudaPointerAttributes a{};auto attr_status=cudaPointerGetAttributes(&a,keys);if(attr_status!=cudaSuccess||a.type!=cudaMemoryTypeDevice){__atomic_store_n(gate,1,__ATOMIC_SEQ_CST);worker.join();throw std::runtime_error("keys freed while pending");}
  __atomic_store_n(gate,1,__ATOMIC_SEQ_CST);worker.join();if(!ok||l.state(id)!=CudaAllocationLedger::State::QUARANTINED)throw std::runtime_error("pending cache not quarantined on destruction"); cudaPointerAttributes retained{};ck(cudaPointerGetAttributes(&retained,keys));if(retained.type!=cudaMemoryTypeDevice)throw std::runtime_error("quarantined key pointer not retained"); bool denied=false;try{reader.complete();}catch(...){denied=true;}if(!denied)throw std::runtime_error("quarantined reader unexpectedly completed");ck(cudaEventDestroy(started));ck(cudaStreamDestroy(stream));ck(cudaFree(out));ck(cudaFreeHost(gate));
  std::cout<<"PASS destructor entered while started GPU consumer pending; actual cache quarantined and retained\n";
 }catch(const std::exception& e){std::cerr<<"FAIL "<<e.what()<<"\n";return 1;}
}
