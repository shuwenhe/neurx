#include "../../backend/platform/cuda/hybrid_attention_cuda.h"
#include "../../backend/platform/cuda/attention_cancellation.h"
#include <iostream>
#include <stdexcept>
#include <vector>
using namespace neurx::cuda::hybrid;
int main() {
  AttentionConfig c{4,1,1,4,4,8,2,10000.,1e-5,false,1,1};
  AttentionWeights w{std::vector<float>(32,.1f),std::vector<float>(16,.1f),
      std::vector<float>(16,.1f),std::vector<float>(16,.1f),
      std::vector<float>(4,1.f),std::vector<float>(4,1.f)};
  FullAttentionSession session(c,w,1ULL<<20,0);
  bool rejected=false;
  try { session.forward(std::vector<float>(4,.1f),0); }
  catch (const std::logic_error&) { rejected=true; }
  if (!rejected || session.length()!=0) return 1;
  auto check=[]{};
  auto authorize=[]{};
  {
    ScopedAttentionCancellation scope(check,authorize);
    auto output=session.forward(std::vector<float>(4,.1f),0);
    if(output.output.size()!=4 || session.length()!=1) return 2;
  }
  std::cout << "PASS unscoped production forward rejected before preparation; explicit scope succeeds\n";
}
