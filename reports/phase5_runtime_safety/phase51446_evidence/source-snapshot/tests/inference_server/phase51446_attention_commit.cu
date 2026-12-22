#include "../../backend/platform/cuda/hybrid_attention_cuda.h"
#include "../../backend/platform/cuda/attention_cancellation.h"
#include "../../src/serving/native/request_lifecycle.h"
#include "../../src/serving/native/resource_ledger.h"
#include <cuda_runtime.h>
#include <iostream>
#include <vector>
using namespace neurx::cuda::hybrid;
namespace neurx::cuda::hybrid { void* neurx_test_last_attention_keys(); uintptr_t neurx_test_last_attention_owner(); void neurx_test_attention_submission_clear(); unsigned neurx_test_attention_submission_count(); }
struct Cancelled{};
static void start(RequestLifecycle& r){using S=RequestLifecycle::State;r.transition(S::AUTHENTICATED);r.transition(S::QUEUED);r.transition(S::RUNNING);}
int main(){
 AttentionConfig c{4,1,1,4,4,8,2,10000.,1e-5,false,1,1};
 AttentionWeights w{std::vector<float>(32,.1f),std::vector<float>(16,.1f),std::vector<float>(16,.1f),std::vector<float>(16,.1f),std::vector<float>(4,1.f),std::vector<float>(4,1.f)};
 for(int order=0;order<2;++order){
  FullAttentionSession session(c,w,1ULL<<20,0);void* ptr=neurx_test_last_attention_keys();auto owner=neurx_test_last_attention_owner();auto id=cuda_allocation_ledger().last_for_address(reinterpret_cast<uintptr_t>(ptr));
  RequestLifecycle request("owner","id");start(request);auto check=[]{};int grants=0;
  auto authorize=[&]{if(order==0&&grants==0)request.cancel("owner");if(!request.try_authorize_submission())throw Cancelled{};++grants;if(order==1&&grants==1)request.cancel("owner");};
  neurx_test_attention_submission_clear();bool caught=false;
  {ScopedAttentionCancellation scope(check,authorize);try{session.forward(std::vector<float>(4,1.f),0);}catch(const Cancelled&){caught=true;}}
  unsigned callbacks=neurx_test_attention_submission_count();cudaPointerAttributes attr{};
  if(!caught||callbacks!=static_cast<unsigned>(order)||cuda_allocation_ledger().state(id)!=CudaAllocationLedger::State::QUARANTINED||cudaPointerGetAttributes(&attr,ptr)!=cudaSuccess||attr.type!=cudaMemoryTypeDevice){std::cerr<<"FAIL order="<<order<<" callbacks="<<callbacks<<" grants="<<grants<<"\n";return 1;}
 }
 std::cout<<"PASS production attention: cancellation-first invokes no callback; authorization-first invokes one and quarantines after cancellation\n";
}
