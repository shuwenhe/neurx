#include "../../backend/platform/cuda/qwen35_model_session.h"
#include "../../backend/platform/cuda/attention_cancellation.h"
#include "../../src/serving/native/resource_ledger.h"
#include <array>
#include <iostream>
#include <memory>
#include <vector>
using namespace neurx::cuda::hybrid;
namespace neurx::cuda::hybrid {
uintptr_t neurx_test_last_model_ledger_owner();
void* neurx_test_last_model_allocation(int);
}
int main(int argc,char** argv) {
  if(argc!=2) return 20;
  auto model=std::make_unique<Qwen35ModelSession>(argv[1],2048,64,12ULL<<30,512ULL<<20);
  auto owner=neurx_test_last_model_ledger_owner();
  auto& ledger=cuda_allocation_ledger();
  std::array<CudaAllocationLedger::Id,6> ids{};
  for(int i=0;i<6;++i) {
    auto p=neurx_test_last_model_allocation(i);
    ids[i]=ledger.last_for_address(reinterpret_cast<uintptr_t>(p));
    if(!p || !ids[i] || ledger.state(ids[i])!=CudaAllocationLedger::State::COMPLETED) {
      std::cerr << "FAIL model allocation missing completed ledger identity " << i << '\n'; return 1;
    }
  }
  if(ledger.outstanding(owner)!=6) return 2;
  auto check=[]{};auto authorize=[]{};
  { ScopedAttentionCancellation scope(check,authorize);
    if(model->prefill({1}).empty()) return 3;
  }
  for(auto id:ids) if(ledger.state(id)!=CudaAllocationLedger::State::COMPLETED || ledger.lease_count(id)<2) return 4;
  model.reset();
  for(auto id:ids) if(ledger.state(id)!=CudaAllocationLedger::State::RELEASED) return 5;
  std::cout << "PASS model session allocations, output-head consumers, and verified release\n";
}
