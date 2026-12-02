#include "qwen35_weight_session.h"
#include <cuda_runtime.h>
#include <algorithm>
#include <array>
#include <list>
#include <map>
#include <mutex>
#include <stdexcept>
#include <utility>
#include <vector>
namespace neurx::cuda::hybrid {
using neurx::runtime::model::TensorSlice;
namespace {
void check(cudaError_t e) { if(e!=cudaSuccess) throw std::runtime_error(std::string("CUDA weight cache: ")+cudaGetErrorString(e)); }
}
struct GpuWeightBuffer {
  void* pointer=nullptr;
  uint64_t bytes=0;
  int device=0;
  std::mutex events_mutex;
  std::vector<cudaEvent_t> events;
  bool idle() {
    std::lock_guard<std::mutex> lock(events_mutex);
    for(auto it=events.begin();it!=events.end();) {
      auto status=cudaEventQuery(*it);
      if(status==cudaErrorNotReady) return false;
      check(status); check(cudaEventDestroy(*it)); it=events.erase(it);
    }
    return true;
  }
  ~GpuWeightBuffer() {
    if (!pointer) return;
    int old=0;
    if(cudaGetDevice(&old)!=cudaSuccess) return;
    if(cudaSetDevice(device)!=cudaSuccess) return;
    for(auto event:events) { cudaEventSynchronize(event); cudaEventDestroy(event); }
    cudaFree(pointer);
    cudaSetDevice(old);
  }
};
const void* GpuWeightLease::data() const { return buffer_->pointer; }
uint64_t GpuWeightLease::size() const { return buffer_->bytes; }
void GpuWeightLease::record_use(cudaStream_t stream) const {
  std::lock_guard<std::mutex> lock(buffer_->events_mutex);
  cudaEvent_t event=nullptr; check(cudaEventCreateWithFlags(&event,cudaEventDisableTiming));
  try { buffer_->events.push_back(event); }
  catch (...) { cudaEventDestroy(event); throw; }
  auto status=cudaEventRecord(event,stream);
  if(status!=cudaSuccess) { buffer_->events.pop_back(); cudaEventDestroy(event); check(cudaStreamSynchronize(stream)); check(status); }
}
struct Qwen35WeightSession::Impl {
  struct Entry { std::shared_ptr<GpuWeightBuffer> buffer; std::list<std::string>::iterator lru; };
  neurx::runtime::model::Qwen35CheckpointBinding binding;
  uint64_t budget;
  int device=0;
  mutable std::mutex mutex;
  std::map<std::string,Entry> entries;
  std::list<std::string> lru;
  WeightCacheStats counters;
  Impl(const std::string& path,uint64_t cap):binding(neurx::runtime::model::Qwen35CheckpointBinding::open(path)),budget(cap) { check(cudaGetDevice(&device)); }
  std::shared_ptr<GpuWeightBuffer> load(const std::string& key,const TensorSlice& slice) {
    std::lock_guard<std::mutex> lock(mutex);
    int current=0; check(cudaGetDevice(&current));
    if(current!=device) throw std::runtime_error("weight cache device mismatch");
    auto found=entries.find(key);
    if(found!=entries.end()) {
      ++counters.hits; lru.splice(lru.begin(),lru,found->second.lru); return found->second.buffer;
    }
    ++counters.misses;
    if(slice.dtype()!="BF16" || slice.size()==0) throw std::invalid_argument("weight cache requires nonempty BF16 slice");
    if(slice.size()>budget) throw std::length_error("weight exceeds GPU cache budget");
    while(counters.resident_bytes>budget-slice.size()) {
      auto victim=lru.end();
      for(auto it=lru.end();it!=lru.begin();) { --it; if(entries.at(*it).buffer.use_count()==1 && entries.at(*it).buffer->idle()) { victim=it; break; } }
      if(victim==lru.end()) throw std::length_error("GPU cache budget exhausted by active leases");
      auto entry=entries.find(*victim);
      counters.resident_bytes-=entry->second.buffer->bytes;
      entries.erase(entry); lru.erase(victim); ++counters.evictions;
    }
    auto buffer=std::make_shared<GpuWeightBuffer>(); buffer->bytes=slice.size(); buffer->device=device;
    check(cudaMalloc(&buffer->pointer,static_cast<size_t>(slice.size())));
    std::array<unsigned char,65536> staging{};
    for(uint64_t offset=0;offset<slice.size();) {
      auto n=std::min<uint64_t>(staging.size(),slice.size()-offset);
      slice.copy(offset,staging.data(),n); counters.bytes_read+=n;
      check(cudaMemcpy(static_cast<unsigned char*>(buffer->pointer)+offset,staging.data(),n,cudaMemcpyHostToDevice));
      counters.h2d_bytes+=n; offset+=n;
    }
    lru.push_front(key);
    try { entries.emplace(key,Entry{buffer,lru.begin()}); }
    catch (...) { lru.pop_front(); throw; }
    counters.resident_bytes+=slice.size(); counters.peak_bytes=std::max(counters.peak_bytes,counters.resident_bytes);
    return buffer;
  }
};
Qwen35WeightSession::Qwen35WeightSession(const std::string& path,uint64_t budget):impl_(std::make_unique<Impl>(path,budget)) {}
Qwen35WeightSession::~Qwen35WeightSession()=default;
neurx::runtime::model::Qwen35LayerBinding Qwen35WeightSession::layer(size_t index) const { return impl_->binding.layer(index); }
GpuWeightLease Qwen35WeightSession::weight(size_t index,const std::string& name) {
  auto view=layer(index); auto it=view.weights.find(name);
  if(it==view.weights.end()) throw std::out_of_range("unknown layer weight: "+name);
  return GpuWeightLease(impl_->load("l/"+std::to_string(index)+"/"+name,it->second));
}
GpuWeightLease Qwen35WeightSession::expert(size_t index,uint64_t id,bool gate_up) {
  auto view=impl_->binding.expert(index,id);
  return GpuWeightLease(impl_->load("e/"+std::to_string(index)+"/"+std::to_string(id)+(gate_up?"/gate_up":"/down"),gate_up?view.gate_up:view.down));
}
WeightCacheStats Qwen35WeightSession::stats() const { std::lock_guard<std::mutex> lock(impl_->mutex); return impl_->counters; }
}
