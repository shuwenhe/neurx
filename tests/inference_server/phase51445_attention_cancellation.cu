#include "../../backend/platform/cuda/hybrid_attention_cuda.h"
#include "../../backend/platform/cuda/attention_cancellation.h"
#include "../../src/serving/native/resource_ledger.h"
#include <cuda_runtime.h>
#include <iostream>
#include <vector>
#include <stdexcept>
using namespace neurx::cuda::hybrid;
namespace neurx::cuda::hybrid { void* neurx_test_last_attention_keys(); uintptr_t neurx_test_last_attention_owner(); }
struct Cancelled {};
int main(){
 AttentionConfig c{4,1,1,4,4,8,2,10000.,1e-5,false,1,1};
 AttentionWeights w{std::vector<float>(32,.1f),std::vector<float>(16,.1f),std::vector<float>(16,.1f),std::vector<float>(16,.1f),std::vector<float>(4,1.f),std::vector<float>(4,1.f)};
 FullAttentionSession session(c,w,1ULL<<20,0);
 auto authorize=[]{};
 int calls=0; auto cancel=[&]{if(++calls==1)throw Cancelled{};}; bool caught=false;
 {ScopedAttentionCancellation scope(cancel,authorize); try{session.forward(std::vector<float>(4,1.f),0);}catch(const Cancelled&){caught=true;}}
 if(!caught || session.length()!=0){std::cerr<<"FAIL cancellation before preparation\n";return 1;}
 session.forward(std::vector<float>(4,1.f),0);session.reset();
 auto ptr=neurx_test_last_attention_keys();auto owner=neurx_test_last_attention_owner();auto id=cuda_allocation_ledger().last_for_address(reinterpret_cast<uintptr_t>(ptr));
 calls=0;auto cancel_prepared=[&]{if(++calls==3)throw Cancelled{};};caught=false;
 {ScopedAttentionCancellation scope(cancel_prepared,authorize);try{session.forward(std::vector<float>(4,1.f),0);}catch(const Cancelled&){caught=true;}}
 if(!caught||cuda_allocation_ledger().state(id)!=CudaAllocationLedger::State::QUARANTINED){std::cerr<<"FAIL prepared cancellation did not quarantine session\n";return 2;}
 cudaPointerAttributes attr{};if(cudaPointerGetAttributes(&attr,ptr)!=cudaSuccess||attr.type!=cudaMemoryTypeDevice)return 3;
 bool denied=false;try{session.reset();}catch(...){denied=true;}if(!denied)return 4;
 FullAttentionSession other(c,w,1ULL<<20,0);
 auto other_ptr=neurx_test_last_attention_keys();auto other_id=cuda_allocation_ledger().last_for_address(reinterpret_cast<uintptr_t>(other_ptr));
 if(other_ptr==ptr || other_id==id){std::cerr<<"FAIL quarantined generation reused\n";return 5;}
 calls=0;auto cancel_after_submit=[&]{if(++calls==4)throw Cancelled{};};caught=false;
 {ScopedAttentionCancellation scope(cancel_after_submit,authorize);try{other.forward(std::vector<float>(4,1.f),0);}catch(const Cancelled&){caught=true;}}
 if(!caught||cuda_allocation_ledger().state(other_id)!=CudaAllocationLedger::State::QUARANTINED)return 6;
 if(cudaPointerGetAttributes(&attr,other_ptr)!=cudaSuccess||attr.type!=cudaMemoryTypeDevice)return 7;
 FullAttentionSession third(c,w,1ULL<<20,0);
 auto third_ptr=neurx_test_last_attention_keys();auto third_id=cuda_allocation_ledger().last_for_address(reinterpret_cast<uintptr_t>(third_ptr));
 if(third_ptr==ptr||third_ptr==other_ptr||third_id==id||third_id==other_id)return 8;
 calls=0;auto cancel_after_wait=[&]{if(++calls==5)throw Cancelled{};};caught=false;
 {ScopedAttentionCancellation scope(cancel_after_wait,authorize);try{third.forward(std::vector<float>(4,1.f),0);}catch(const Cancelled&){caught=true;}}
 if(!caught||cuda_allocation_ledger().state(third_id)!=CudaAllocationLedger::State::QUARANTINED)return 9;
 if(cudaPointerGetAttributes(&attr,third_ptr)!=cudaSuccess||attr.type!=cudaMemoryTypeDevice)return 10;
 std::cout<<"PASS pre-preparation recovery, cancellation after reservation, submission and conflicting dependency preparation; distinct generations retained\n";
}
