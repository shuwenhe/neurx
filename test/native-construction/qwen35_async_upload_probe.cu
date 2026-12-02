#include "../../backend/platform/cuda/qwen35_async_upload.h"
#include "../../src/runtime/model/mapped_weight_store.h"
#include <cuda_runtime.h>
#include <iostream>
#include <stdexcept>
using namespace neurx::cuda::hybrid;
static void ck(cudaError_t s){if(s!=cudaSuccess)throw std::runtime_error(cudaGetErrorString(s));}
int main(int argc,char** argv){
  if(argc!=2)return 2;
  try {
    auto store=neurx::runtime::model::MappedWeightStore::open(argv[1]);
    auto slice=store.rows("model.language_model.embed_tokens.weight",0,1);
    cudaStream_t copy,reader,reader2; ck(cudaStreamCreateWithFlags(&copy,cudaStreamNonBlocking));ck(cudaStreamCreateWithFlags(&reader,cudaStreamNonBlocking));ck(cudaStreamCreateWithFlags(&reader2,cudaStreamNonBlocking));
    bool rejected=false;try { AsyncWeightUpload invalid(slice,slice.size()-1,copy); } catch(const std::length_error&) { rejected=true; }
    if(!rejected)throw std::runtime_error("budget was not enforced");
    {
      AsyncWeightUpload upload(slice,slice.size(),copy);
      upload.wait_on(reader);
      upload.wait_on(reader2);
      unsigned short *result=nullptr,*result2=nullptr;
      ck(cudaMallocHost(&result,16));ck(cudaMallocHost(&result2,16));
      ck(cudaMemcpyAsync(result,upload.data(),16,cudaMemcpyDeviceToHost,reader));
      ck(cudaMemcpyAsync(result2,upload.data(),16,cudaMemcpyDeviceToHost,reader2));
      upload.record_use(reader);upload.record_use(reader2);
      upload.close();
      if(result[0]!=0x3f80 || result[7]!=0x3f80 || result2[0]!=0x3f80 || result2[7]!=0x3f80)throw std::runtime_error("wrong contents");
      ck(cudaFreeHost(result));ck(cudaFreeHost(result2));
      bool closed=false;try { upload.wait_on(reader); } catch(const std::logic_error&) { closed=true; }
      if(!closed)throw std::runtime_error("closed upload accepted");
    }
    ck(cudaStreamDestroy(reader2));ck(cudaStreamDestroy(reader));ck(cudaStreamDestroy(copy));
    std::cout<<"PASS async upload event dependency and budget\n";
  }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
