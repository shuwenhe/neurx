#include "../../backend/platform/cuda/hybrid_attention_cuda.h"
#include "../../backend/platform/cuda/attention_cancellation.h"
#include "../../src/serving/native/resource_ledger.h"
#include <iostream>
#include <vector>
namespace neurx::cuda::hybrid { void* neurx_test_last_attention_positions(); }
using namespace neurx::cuda::hybrid;
int main(){
 AttentionConfig c{4,1,1,4,4,8,2,10000.,1e-5,false,1,1};
 AttentionWeights w{std::vector<float>(32,.1f),std::vector<float>(16,.1f),std::vector<float>(16,.1f),std::vector<float>(16,.1f),std::vector<float>(4,1.f),std::vector<float>(4,1.f)};
 Qwen35MropePositions p{{0},{0},{0}};
 auto check=[]{}; auto authorize=[]{};
 ScopedAttentionCancellation scope(check,authorize);
 FullAttentionSession s(c,w,1ULL<<20,0);s.forward(std::vector<float>(4,.1f),0,false,&p);
 auto id=cuda_allocation_ledger().last_for_address(reinterpret_cast<uintptr_t>(neurx_test_last_attention_positions()));
 if(!id || cuda_allocation_ledger().lease_count(id)!=3 || cuda_allocation_ledger().state(id)!=CudaAllocationLedger::State::RELEASED){std::cerr<<"FAIL production attention did not release after position upload and two readers\n";return 1;}
 std::cout<<"PASS production mRoPE allocation released after position upload and two independent readers\n";
}
