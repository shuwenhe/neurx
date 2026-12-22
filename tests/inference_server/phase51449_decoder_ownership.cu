#include "../../backend/platform/cuda/hybrid_decoder_layer.h"
#include "../../backend/platform/cuda/attention_cancellation.h"
#include "../../src/serving/native/resource_ledger.h"
#include <cuda_runtime.h>
#include <array>
#include <cstdlib>
#include <iostream>
#include <memory>
#include <vector>
using namespace neurx::cuda::hybrid;
namespace neurx::cuda::hybrid {
uintptr_t neurx_test_last_decoder_ledger_owner();
void* neurx_test_last_decoder_allocation(int);
}
int main() {
  AttentionConfig c{4,1,1,4,4,8,2,10000.,1e-5,false,1,1};
  AttentionWeights w{std::vector<float>(32,.1f),std::vector<float>(16,.1f),
    std::vector<float>(16,.1f),std::vector<float>(16,.1f),
    std::vector<float>(4,1.f),std::vector<float>(4,1.f)};
  auto mixer=std::make_unique<FullAttentionSession>(c,w,1ULL<<20,0);
  auto decoder=std::make_unique<HybridDecoderLayer>(std::move(mixer),std::vector<float>(4,1.f),4,2,1e-5,1);
  auto owner=neurx_test_last_decoder_ledger_owner();
  std::array<CudaAllocationLedger::Id,4> ids{};
  auto& ledger=cuda_allocation_ledger();
  for(int i=0;i<4;++i) {
    auto ptr=neurx_test_last_decoder_allocation(i);
    ids[i]=ledger.last_for_address(reinterpret_cast<uintptr_t>(ptr));
    if(!ptr || !ids[i] || ledger.state(ids[i])!=CudaAllocationLedger::State::COMPLETED) {
      std::cerr << "FAIL decoder allocation missing completed ledger identity " << i << '\n'; return 1;
    }
  }
  if(ledger.outstanding(owner)!=4) return 2;
  bool denied=false;
  try { decoder->forward(std::vector<float>(4,.1f),0); }
  catch (const std::logic_error&) { denied=true; }
  if(!denied) return 9;
  for(auto id:ids) if(ledger.state(id)!=CudaAllocationLedger::State::COMPLETED) return 10;
  auto check=[]{};auto authorize=[]{};
  { ScopedAttentionCancellation scope(check,authorize);
    auto result=decoder->forward(std::vector<float>(4,.1f),0);
    if(result.output.size()!=4) return 3;
  }
  for(auto id:ids) if(ledger.state(id)!=CudaAllocationLedger::State::COMPLETED || ledger.lease_count(id)<2) return 4;
  decoder.reset();
  for(auto id:ids) if(ledger.state(id)!=CudaAllocationLedger::State::RELEASED) return 5;
  auto failing_mixer=std::make_unique<FullAttentionSession>(c,w,1ULL<<20,0);
  auto failing=std::make_unique<HybridDecoderLayer>(std::move(failing_mixer),std::vector<float>(4,1.f),4,2,1e-5,2);
  std::array<void*,4> pointers{};
  for(int i=0;i<4;++i) {
    pointers[i]=neurx_test_last_decoder_allocation(i);
    ids[i]=ledger.last_for_address(reinterpret_cast<uintptr_t>(pointers[i]));
  }
  setenv("NEURX_TEST_GROUP_RECORD_FAILURE","1",1);
  bool caught=false;
  { ScopedAttentionCancellation scope(check,authorize);
    try { failing->forward(std::vector<float>(4,.1f),0); } catch (...) { caught=true; }
  }
  unsetenv("NEURX_TEST_GROUP_RECORD_FAILURE");
  if(!caught) return 6;
  for(int i=0;i<3;++i) if(ledger.state(ids[i])!=CudaAllocationLedger::State::QUARANTINED) return 7;
  bool reset_denied=false;
  try { failing->reset(); } catch (...) { reset_denied=true; }
  if(!reset_denied) { std::cerr << "FAIL reset accepted quarantined decoder\n"; return 11; }
  failing.reset();
  for(int i=0;i<3;++i) {
    cudaPointerAttributes attr{};
    if(ledger.state(ids[i])!=CudaAllocationLedger::State::QUARANTINED ||
       cudaPointerGetAttributes(&attr,pointers[i])!=cudaSuccess || attr.type!=cudaMemoryTypeDevice) return 8;
  }
  std::cout << "PASS decoder registered allocations, tracked forward consumers, and verified release\n";
  std::cout << "PASS simulated decoder event-record interruption retains quarantined allocations\n";
}
