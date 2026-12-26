#include "../../src/runtime/model/glm47/generation_gpu.h"
#include "../../src/runtime/model/glm47/decoder_gpu.h"
#include <cuda_runtime.h>
#include <iostream>
#include <stdexcept>
#include <vector>
using namespace neurx::glm47;
void check(cudaError_t e){if(e!=cudaSuccess)throw std::runtime_error(cudaGetErrorString(e));}
int main(int argc,char** argv){try{
 if(argc<2||argc>3){std::cerr<<"usage: lifecycle_test MODEL.gguf [REQUESTS]\n";return 2;}
 int count=argc==3?std::stoi(argv[2]):10;if(count<2||count>1000)throw std::invalid_argument("invalid request count");
 check(cudaSetDevice(0));check(cudaFree(nullptr));size_t free0,total;check(cudaMemGetInfo(&free0,&total));
 for(size_t capacity:{32u,128u,512u,1024u,2048u}){
  {GlmGpuDecoder decoder(argv[1],1,capacity);if(decoder.position()!=0||decoder.kv_bytes()!=47*capacity*576*sizeof(float))throw std::runtime_error("capacity accounting");}
  size_t now;check(cudaMemGetInfo(&now,&total));std::cout<<"capacity="<<capacity<<" free_bytes="<<now<<'\n'<<std::flush;
  if(now+8*1024*1024<free0)throw std::runtime_error("capacity allocation not released");
 }
 bool invalid=false;try{GlmGpuDecoder d(argv[1],1,2049);}catch(const std::invalid_argument&){invalid=true;}if(!invalid)throw std::runtime_error("invalid capacity accepted");
 GenerationOptions opts;opts.max_tokens=1;std::vector<int32_t> first[2];std::string text[2];
 for(int i=0;i<count;i++){
  int which=i%2;std::vector<ChatMessage> msg{{"user",which?"Hi":""}};
  if(i==5){GenerationOptions bad=opts;bad.kv_budget_bytes=1;bool rejected=false;try{generate_gpu(argv[1],msg,bad);}catch(const std::invalid_argument&){rejected=true;}if(!rejected)throw std::runtime_error("KV budget accepted");}
  auto result=generate_gpu(argv[1],msg,opts);if(i<2){first[which]=result.generated_ids;text[which]=result.text;}else if(first[which]!=result.generated_ids||text[which]!=result.text)throw std::runtime_error("cross-request output changed");
  size_t now;check(cudaMemGetInfo(&now,&total));std::cout<<"request="<<i<<" free_bytes="<<now<<" token="<<result.generated_ids.at(0)<<'\n'<<std::flush;
  if(now+8*1024*1024<free0)throw std::runtime_error("GPU memory not returned");
 }
 std::cout<<"PASS capacity allocations, "<<count<<" alternating requests, budget rejection and recovery\n";return 0;
 }catch(const std::exception&e){std::cerr<<"FAIL "<<e.what()<<'\n';return 1;}}
