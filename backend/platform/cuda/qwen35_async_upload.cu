#include "qwen35_async_upload.h"
#include <stdexcept>
#include <string>
#include <vector>
namespace neurx::cuda::hybrid {
namespace { void check(cudaError_t e) { if(e!=cudaSuccess)throw std::runtime_error(std::string("async weight upload: ")+cudaGetErrorString(e)); } }
struct AsyncWeightUpload::Impl {
  void* host=nullptr; void* device=nullptr;
  cudaEvent_t ready=nullptr; cudaStream_t copy=nullptr; cudaStream_t reclaim=nullptr;
  std::vector<cudaEvent_t> uses;
  bool recorded=false;
  void close() {
    if(!host && !device && !ready && !reclaim) return;
    // The copy event protects the pinned allocation. Teardown is explicitly blocking.
    if(recorded) check(cudaEventSynchronize(ready));
    if(host) { check(cudaFreeHost(host));host=nullptr; }
    if(device) {
      if(recorded) check(cudaStreamWaitEvent(reclaim,ready,0));
      for(auto event:uses) check(cudaStreamWaitEvent(reclaim,event,0));
      check(cudaFreeAsync(device,reclaim)); device=nullptr;
      check(cudaStreamSynchronize(reclaim));
    }
    for(auto event:uses) check(cudaEventDestroy(event));
    uses.clear();
    if(ready) { check(cudaEventDestroy(ready));ready=nullptr; recorded=false; }
    if(reclaim) { check(cudaStreamDestroy(reclaim));reclaim=nullptr; }
  }
  ~Impl() { try { close(); } catch(...) {} }
};
AsyncWeightUpload::AsyncWeightUpload(const neurx::runtime::model::TensorSlice& slice,uint64_t budget,cudaStream_t stream):impl_(std::make_unique<Impl>()) {
  if(slice.dtype()!="BF16" || slice.size()==0)throw std::invalid_argument("expected nonempty BF16 slice");
  if(slice.size()>budget || slice.size()>SIZE_MAX)throw std::length_error("async upload budget exceeded");
  auto& p=*impl_;p.copy=stream;
  check(cudaStreamCreateWithFlags(&p.reclaim,cudaStreamNonBlocking));
  check(cudaEventCreateWithFlags(&p.ready,cudaEventDisableTiming));
  check(cudaMallocHost(&p.host,static_cast<size_t>(slice.size())));
  slice.copy(0,p.host,slice.size());
  check(cudaMallocAsync(&p.device,static_cast<size_t>(slice.size()),stream));
  try {
    check(cudaMemcpyAsync(p.device,p.host,static_cast<size_t>(slice.size()),cudaMemcpyHostToDevice,stream));
    check(cudaEventRecord(p.ready,stream));p.recorded=true;
  } catch (...) {
    cudaStreamSynchronize(stream);
    throw;
  }
}
AsyncWeightUpload::~AsyncWeightUpload()=default;
const void* AsyncWeightUpload::data() const { if(!impl_->device)throw std::logic_error("upload closed"); return impl_->device; }
void AsyncWeightUpload::wait_on(cudaStream_t stream) const { if(!impl_->recorded)throw std::logic_error("upload closed");check(cudaStreamWaitEvent(stream,impl_->ready,0)); }
void AsyncWeightUpload::record_use(cudaStream_t stream) {
  if(!impl_->device)throw std::logic_error("upload closed");
  cudaEvent_t event=nullptr;
  auto create_status=cudaEventCreateWithFlags(&event,cudaEventDisableTiming);
  if(create_status!=cudaSuccess) { cudaStreamSynchronize(stream);check(create_status); }
  try { impl_->uses.push_back(event); }
  catch(...) { cudaEventDestroy(event);cudaStreamSynchronize(stream);throw; }
  auto status=cudaEventRecord(event,stream);
  if(status!=cudaSuccess) { impl_->uses.pop_back();cudaEventDestroy(event);cudaStreamSynchronize(stream);check(status); }
}
void AsyncWeightUpload::close() { impl_->close(); }
}
