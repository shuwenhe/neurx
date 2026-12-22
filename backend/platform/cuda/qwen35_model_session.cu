#include "qwen35_model_session.h"
#include "qwen35_cache_capacity.h"
#include "qwen35_diagnostic_capture.h"
#include "hybrid_complete_stack.h"
#include "hybrid_layer_ops.cuh"
#include "qwen35_real_layer.h"
#include "cuda_resource_use.cuh"
#include "attention_cancellation.h"
#include "../../../src/runtime/model/qwen35_image_positions.h"
#include "../../../src/runtime/model/strict_model_json.h"

#include <cuda_bf16.h>
#include <algorithm>
#include <cmath>
#include <chrono>
#ifdef NEURX_TEST_FAILURE_INJECTION
#include <cstdio>
#endif
#include <limits>
#include <mutex>
#include <sstream>
#include <stdexcept>

namespace neurx::cuda::hybrid {
#ifdef NEURX_TEST_FAILURE_INJECTION
static uintptr_t phase51449_model_owner = 0;
static void* phase51449_model_allocations[6]{};
uintptr_t neurx_test_last_model_ledger_owner() { return phase51449_model_owner; }
void* neurx_test_last_model_allocation(int i) { return i>=0 && i<6 ? phase51449_model_allocations[i] : nullptr; }
#endif
namespace {

void check(cudaError_t status) {
  if (status != cudaSuccess) throw std::runtime_error(cudaGetErrorString(status));
}

uint64_t cache_product(uint64_t a, uint64_t b) {
  if (b && a > std::numeric_limits<uint64_t>::max() / b)
    throw std::overflow_error("expert cache admission rejected: cache size overflow");
  return a * b;
}

__global__ void cast_hidden(const float* input, __nv_bfloat16* output, int hidden) {
  const int i = blockIdx.x * blockDim.x + threadIdx.x;
  if (i < hidden) output[i] = __float2bfloat16_rn(input[i]);
}

}

struct Qwen35ModelSession::Impl {
  using Clock = std::chrono::steady_clock;
  Clock::time_point start = Clock::now();
  runtime::model::Qwen35CheckpointBinding checkpoint;
  double checkpoint_time = std::chrono::duration<double>(Clock::now() - start).count();
  double binding_time = 0;
  int context, chunk;
  int hidden = 0, vocab = 0, device = 0;
  std::string directory;
  bool multimodal_positioning = false;
  int next_rope_position = 0;
  uint64_t used = 0;
  bool usable = true;
  mutable std::mutex mutex;
  std::unique_ptr<CompleteDecoderStack> stack;
  std::vector<size_t> cache_slots;
  float *input = nullptr, *normalized = nullptr, *scale = nullptr, *logits = nullptr;
  __nv_bfloat16 *activation = nullptr, *head = nullptr;
  struct Allocation { void* pointer; CudaAllocationLedger::Id id; };
  std::vector<Allocation> allocations;
  uintptr_t ledger_owner() const { return reinterpret_cast<uintptr_t>(this); }
  CudaAllocationLedger::Id allocation_id(void* pointer) const {
    for (const auto& a:allocations) if(a.pointer==pointer) return a.id;
    throw std::logic_error("model allocation not enrolled");
  }

  Impl(const std::string& directory, int capacity, int max_chunk)
      : checkpoint(runtime::model::Qwen35CheckpointBinding::open(directory)),
        context(capacity), chunk(max_chunk), directory(directory) {
    check(cudaGetDevice(&device));
  }

  ~Impl() {
    int previous = device;
    if(cudaGetDevice(&previous)!=cudaSuccess || cudaSetDevice(device)!=cudaSuccess) {
      for(const auto& a:allocations) try { cuda_allocation_ledger().quarantine(a.id,ledger_owner(),"model device selection failed"); } catch (...) {}
      return;
    }
    stack.reset();
    for(const auto& a:allocations) {
      bool released=false;
      try { released=cuda_allocation_ledger().release(a.id,ledger_owner(),[&]{return cudaFree(a.pointer)==cudaSuccess;}); } catch (...) {}
      if(!released) try { cuda_allocation_ledger().quarantine(a.id,ledger_owner(),"model release denied or failed"); } catch (...) {}
    }
    cudaSetDevice(previous);
  }

  template<class T>
  void allocate(T*& ptr, uint64_t count, uint64_t budget, uint64_t headroom) {
    if (count > (budget - used) / sizeof(T)) throw std::runtime_error("Qwen model budget exceeded");
    const uint64_t bytes = count * sizeof(T);
    size_t available, total;
    check(cudaMemGetInfo(&available, &total));
    if (headroom > available || bytes > available - headroom)
      throw std::runtime_error("Qwen model GPU memory admission rejected");
    T* allocated=nullptr;
    check(cudaMalloc(&allocated, bytes));
    CudaAllocationLedger::Id id=0;
    try { id=cuda_allocation_ledger().register_allocation(reinterpret_cast<uintptr_t>(allocated),ledger_owner(),device,bytes,true); }
    catch (...) { throw std::runtime_error("model registration failed; allocation retained"); }
    if(!id) throw std::runtime_error("model registration denied; allocation retained");
    try { allocations.push_back({allocated,id}); }
    catch (...) { try { cuda_allocation_ledger().quarantine(id,ledger_owner(),"model bookkeeping failed"); } catch (...) {} throw; }
    CudaResourceUse initial(cuda_allocation_ledger(),id,ledger_owner(),allocated,device,nullptr,false,CudaAllocationLedger::AccessMode::WRITE);
    initial.submit_scoped([](CudaScopedAccess&){});
    initial.complete();
    ptr=allocated;
    used += bytes;
  }

  void initialize(uint64_t budget, uint64_t headroom, uint64_t cache_budget) {
    const auto binding_start = Clock::now();
    const auto& c = checkpoint.config();
    if (c.weight_dtype != "bfloat16")
      throw std::invalid_argument("Qwen CUDA inference requires a BF16 checkpoint");
    if (c.hidden_size > std::numeric_limits<int>::max() ||
        c.vocab_size > std::numeric_limits<int>::max() - 255)
      throw std::invalid_argument("Qwen model dimension exceeds CUDA session range");
    hidden = static_cast<int>(c.hidden_size);
    vocab = static_cast<int>(c.vocab_size);
    // The two BF16 expert tensors contain 3 * hidden * intermediate elements.
    const uint64_t bytes_per_slot = cache_product(cache_product(cache_product(6, c.hidden_size),
                                                                 c.moe.intermediate), c.layer_types.size());
    const uint64_t minimum_cache_bytes = cache_product(bytes_per_slot, c.moe.top_k);
    size_t initial_free = 0, total_memory = 0;
    check(cudaMemGetInfo(&initial_free, &total_memory));
    const auto reject_cache = [&](const char* reason, uint64_t available_slots, size_t free_bytes) {
      std::ostringstream msg;
      msg << "expert cache admission rejected: " << reason
          << "; requested_cache_budget=" << cache_budget
          << " minimum_required_budget=" << minimum_cache_bytes
          << " available_gpu_memory=" << free_bytes
          << " required_slots=" << c.moe.top_k
          << " available_slots=" << available_slots;
      throw std::runtime_error(msg.str());
    };
    if (!bytes_per_slot || !c.moe.top_k)
      reject_cache("invalid cache dimensions", 0, initial_free);
    if (cache_budget && cache_budget / bytes_per_slot < c.moe.top_k)
      reject_cache("insufficient expert cache capacity", cache_budget / bytes_per_slot, initial_free);
    if (cache_budget && (cache_budget / bytes_per_slot > 28 ||
                         cache_budget / bytes_per_slot > c.moe.experts))
      reject_cache("requested slots exceed supported cache capacity", std::min<uint64_t>(28, c.moe.experts), initial_free);
    if (cache_budget) {
      const auto requested_slots = cache_budget / bytes_per_slot;
      const auto initially_available = std::min<uint64_t>(budget / bytes_per_slot,
          initial_free > headroom ? (initial_free - headroom) / bytes_per_slot : 0);
      if (requested_slots > initially_available)
        reject_cache("insufficient device budget or GPU memory before model allocation", initially_available, initial_free);
    }
    std::vector<std::unique_ptr<CompleteDecoderLayer>> layers;
    std::vector<std::function<ExpertWeights(int32_t)>> loaders;
    for (size_t index = 0; index < c.layer_types.size(); ++index) {
      auto layer = bind_qwen35_layer(checkpoint, index, context, chunk, budget - used, headroom);
      used += layer->allocated_bytes();
      layers.push_back(std::move(layer));
      loaders.emplace_back([this, index](int32_t expert) {
        return read_qwen35_expert(checkpoint, index, expert);
      });
    }
    allocate(input, hidden, budget, headroom);
    allocate(normalized, hidden, budget, headroom);
    allocate(scale, hidden, budget, headroom);
    allocate(activation, hidden, budget, headroom);
    allocate(logits, vocab, budget, headroom);
    allocate(head, uint64_t(vocab) * hidden, budget, headroom);
#ifdef NEURX_TEST_FAILURE_INJECTION
    phase51449_model_owner=reinterpret_cast<uintptr_t>(this);
    phase51449_model_allocations[0]=input; phase51449_model_allocations[1]=normalized;
    phase51449_model_allocations[2]=scale; phase51449_model_allocations[3]=activation;
    phase51449_model_allocations[4]=logits; phase51449_model_allocations[5]=head;
#endif

    auto norm = read_qwen35_bf16(checkpoint.final_norm());
    for (float& value : norm) value += 1.0f;
    {
      CudaResourceTransaction upload(cuda_allocation_ledger(),device,nullptr,{{allocation_id(scale),ledger_owner(),scale,CudaAllocationLedger::AccessMode::WRITE}});
      upload.submit([&](CudaScopedGroupAccess& access) { access.launch([&](void* const* p,cudaStream_t) {
        check(cudaMemcpy(p[0],norm.data(),norm.size()*sizeof(float),cudaMemcpyHostToDevice));
      }); });
      upload.complete();
    }

    constexpr int tile_rows = 1024;
    std::vector<uint16_t> staging(size_t(std::min(vocab, tile_rows)) * hidden);
    {
      CudaResourceTransaction upload(cuda_allocation_ledger(),device,nullptr,{{allocation_id(head),ledger_owner(),head,CudaAllocationLedger::AccessMode::WRITE}});
      upload.submit([&](CudaScopedGroupAccess& access) { access.launch([&](void* const* p,cudaStream_t) {
        for (int first=0;first<vocab;) {
          const int rows=std::min(tile_rows,vocab-first);
          const auto slice=checkpoint.lm_head_rows(first,rows);
          slice.copy(0,staging.data(),slice.size());
          check(cudaMemcpy(static_cast<__nv_bfloat16*>(p[0])+size_t(first)*hidden,staging.data(),slice.size(),cudaMemcpyHostToDevice));
          first+=rows;
        }
      }); });
      upload.complete();
    }
    // Reserve optional cache storage only after the mandatory layers and
    // output head have passed admission.
    size_t available, total;
    check(cudaMemGetInfo(&available, &total));
    const uint64_t room = std::min(budget - used, available > headroom ? available - headroom : 0);
    const uint64_t slots = qwen35_cache_capacity(cache_budget ? cache_budget : room,
                                                  bytes_per_slot, c.moe.experts, c.moe.top_k);
    if (slots < c.moe.top_k)
      reject_cache("insufficient expert cache capacity", slots, available);
    if (slots > room / bytes_per_slot)
      reject_cache("insufficient device budget or GPU memory after reserve", room / bytes_per_slot, available);
    for (auto& layer : layers) {
      const uint64_t previous = layer->allocated_bytes();
      // A failure throws while layers are local, destroying all earlier allocations.
      if (!layer->try_enable_decode_cache(static_cast<int>(slots)))
        reject_cache("CUDA cache allocation failed; all layers rolled back", room / bytes_per_slot, available);
      const auto actual_slots = layer->decode_cache_slots();
      if (actual_slots != slots)
        reject_cache("per-layer cache capacity mismatch", actual_slots, available);
      cache_slots.push_back(actual_slots);
      used += layer->allocated_bytes() - previous;
    }
    stack = std::make_unique<CompleteDecoderStack>(std::move(layers), std::move(loaders), hidden, chunk);
    binding_time = std::chrono::duration<double>(Clock::now() - binding_start).count();
  }

  void check_device() const {
    int current;
    check(cudaGetDevice(&current));
    if (current != device) throw std::runtime_error("Qwen model device mismatch");
  }

  struct ImageInput {
    const std::vector<Qwen35ImageSpan>& spans;
    runtime::model::Qwen35ImagePositions positions;
  };
  std::vector<float> run(const std::vector<int32_t>& tokens, bool decode,
                         std::vector<std::vector<float>>* trace = nullptr,
                         const ImageInput* image = nullptr) {
    std::lock_guard<std::mutex> lock(mutex);
    check_device();
    if (!usable) throw std::runtime_error("Qwen model session requires reset");
    if (decode && stack->length() == 0) throw std::logic_error("Qwen decode requires prefill");
    if (tokens.empty() || tokens.size() > size_t(context - stack->length()))
      throw std::invalid_argument("Qwen input exceeds session context or is empty");
    for (const int32_t token : tokens)
      if (token < 0 || token >= vocab) throw std::out_of_range("Qwen token ID out of range");
    if (image && (decode || stack->length() != 0 || multimodal_positioning))
      throw std::invalid_argument("image prefill requires an empty session");
    if (!image && multimodal_positioning && tokens.size() > size_t(INT32_MAX-next_rope_position))
      throw std::invalid_argument("multimodal position overflow");

    usable = false;
    DiagnosticCapture capture;
    const bool capture_image = image && capture.enabled();
    if (capture_image) {
      std::vector<int32_t> mask(tokens.size(),0), axes;
      for (const auto& span:image->spans)
        for (size_t i=0;i<span.embeddings.size()/size_t(hidden);++i) mask[span.offset+i]=1;
      capture.write("image_token_mask",mask,{mask.size()});
      for (const auto* axis : {&image->positions.time,&image->positions.height,&image->positions.width})
        axes.insert(axes.end(),axis->begin(),axis->end());
      capture.write("position_ids",axes,{3,tokens.size()});
      capture.write("mrope_delta",std::vector<int32_t>{image->positions.next_position-int(tokens.size())},{1});
    }
    CompleteStackTrace state;
    for (size_t first = 0; first < tokens.size();) {
      const size_t rows = std::min(size_t(chunk), tokens.size() - first);
      std::vector<float> embedded;
      embedded.reserve(rows * hidden);
      for (size_t i = 0; i < rows; ++i) {
        const size_t token_index=first+i;
        const Qwen35ImageSpan* selected=nullptr;
        if(image)for(const auto& span:image->spans)
          if(token_index>=span.offset && token_index-span.offset<span.embeddings.size()/size_t(hidden)){selected=&span;break;}
        if(selected){
          auto begin=selected->embeddings.begin()+(token_index-selected->offset)*hidden;
          embedded.insert(embedded.end(),begin,begin+hidden);
        } else {
          const auto row=read_qwen35_bf16(checkpoint.embedding_row(tokens[token_index]));
          embedded.insert(embedded.end(),row.begin(),row.end());
        }
      }
      Qwen35MropePositions axis;
      if(image){
        axis.time.assign(image->positions.time.begin()+first,image->positions.time.begin()+first+rows);
        axis.height.assign(image->positions.height.begin()+first,image->positions.height.begin()+first+rows);
        axis.width.assign(image->positions.width.begin()+first,image->positions.width.begin()+first+rows);
      } else if(multimodal_positioning){
        for(size_t i=0;i<rows;++i){int p=next_rope_position+int(first+i);axis.time.push_back(p);axis.height.push_back(p);axis.width.push_back(p);}
      }
      const auto* positions=(image||multimodal_positioning)?&axis:nullptr;
      const bool trace_chunk = trace && first + rows == tokens.size();
      if(capture_image) capture.write("inputs_embeds_chunk_"+std::to_string(first),embedded,{rows,size_t(hidden)});
      state = decode ? stack->decode(embedded,false,positions) : stack->prefill(embedded,trace_chunk||capture_image,positions);
      if(capture_image) for(size_t i=0;i<state.layer_outputs.size();++i)
        capture.write("language_layer_"+std::to_string(i)+"_chunk_"+std::to_string(first),state.layer_outputs[i],{rows,size_t(hidden)});
      first += rows;
    }
    std::vector<float> result(vocab);
    using Mode=CudaAllocationLedger::AccessMode;
    check_attention_cancellation();
    CudaResourceTransaction output_work(cuda_allocation_ledger(),device,nullptr,{
      {allocation_id(input),ledger_owner(),input,Mode::WRITE},
      {allocation_id(normalized),ledger_owner(),normalized,Mode::WRITE},
      {allocation_id(scale),ledger_owner(),scale,Mode::READ},
      {allocation_id(activation),ledger_owner(),activation,Mode::WRITE},
      {allocation_id(logits),ledger_owner(),logits,Mode::WRITE},
      {allocation_id(head),ledger_owner(),head,Mode::READ}});
    check_attention_cancellation();
    authorize_attention_submission();
    output_work.submit([&](CudaScopedGroupAccess& access) { access.launch([&](void* const* p,cudaStream_t stream) {
      check(cudaMemcpy(p[0],state.output.data()+state.output.size()-hidden,size_t(hidden)*sizeof(float),cudaMemcpyHostToDevice));
      layer_ops::rms_norm<<<1,1,0,stream>>>(static_cast<float*>(p[0]),static_cast<float*>(p[2]),static_cast<float*>(p[1]),1,hidden,checkpoint.config().rms_epsilon);
      check(cudaGetLastError());
      if(capture_image){std::vector<float> values(hidden);check(cudaMemcpy(values.data(),p[1],size_t(hidden)*sizeof(float),cudaMemcpyDeviceToHost));capture.write("final_rms_norm",values,{size_t(hidden)});}
      cast_hidden<<<layer_ops::blocks(hidden),256,0,stream>>>(static_cast<float*>(p[1]),static_cast<__nv_bfloat16*>(p[3]),hidden);
      check(cudaGetLastError());
      launch_router_bf16(p[3],p[5],static_cast<float*>(p[4]),1,hidden,vocab,stream);
      check(cudaMemcpy(result.data(),p[4],result.size()*sizeof(float),cudaMemcpyDeviceToHost));
    }); });
    output_work.complete();
    for (float& value : result) value = __bfloat162float(__float2bfloat16_rn(value));
    if (!std::all_of(result.begin(), result.end(), [](float value) { return std::isfinite(value); }))
      throw std::runtime_error("nonfinite Qwen logits");
    if (trace) *trace = std::move(state.layer_outputs);
    if(image){multimodal_positioning=true;next_rope_position=image->positions.next_position;}
    else if(multimodal_positioning)next_rope_position+=int(tokens.size());
    usable = true;
    return result;
  }
};

Qwen35ModelSession::Qwen35ModelSession(const std::string& directory, int context, int chunk,
                                       uint64_t budget, uint64_t headroom, uint64_t cache_budget)
    : impl_(std::make_unique<Impl>(directory, context, chunk)) {
  impl_->initialize(budget, headroom, cache_budget);
}
Qwen35ModelSession::~Qwen35ModelSession() {
#ifdef NEURX_TEST_FAILURE_INJECTION
  std::fputs("test_model_destructor_entered\n", stderr);
  std::fflush(stderr);
#endif
}

const runtime::model::HybridDecoderConfig& Qwen35ModelSession::config() const {
  return impl_->checkpoint.config();
}
std::vector<float> Qwen35ModelSession::prefill(const std::vector<int32_t>& tokens,
                                               std::vector<std::vector<float>>* trace) {
  return impl_->run(tokens, false, trace);
}
std::vector<float> Qwen35ModelSession::prefill_image(const std::vector<int32_t>& tokens,size_t offset,
    const std::vector<float>& embeddings,int gh,int gw) {
  return prefill_images(tokens,{{offset,embeddings,gh,gw}});
}
std::vector<float> Qwen35ModelSession::prefill_images(const std::vector<int32_t>& tokens,
    const std::vector<Qwen35ImageSpan>& images) {
  constexpr int merge=2;
  if(images.empty()||tokens.size()>size_t(INT32_MAX))throw std::invalid_argument("empty images or token span too long");
  const auto cfg=runtime::model::detail::strict_parse(runtime::model::detail::read_small_file(impl_->directory+"/config.json"));
  if(runtime::model::detail::natural(cfg.at("vision_config").at("spatial_merge_size"))!=uint64_t(merge))
    throw std::invalid_argument("unsupported image merge size");
  const auto image_id=runtime::model::detail::natural(cfg.at("image_token_id"));
  runtime::model::Qwen35ImagePositions positions{{},{},{},0};size_t cursor=0;int current=0;
  auto text=[&](int p){positions.time.push_back(p);positions.height.push_back(p);positions.width.push_back(p);};
  for(const auto& image:images){
    int gh=image.grid_height,gw=image.grid_width;
    if(gh<=0||gw<=0||gh%merge||gw%merge||uint64_t(gh)*gw>1048576||image.offset<cursor||image.offset>tokens.size())
      throw std::invalid_argument("invalid or overlapping image grid/span");
    size_t count=size_t(gh/merge)*size_t(gw/merge);
    if(count>tokens.size()-image.offset||image.embeddings.size()!=count*size_t(impl_->hidden)||
       !std::all_of(image.embeddings.begin(),image.embeddings.end(),[](float v){return std::isfinite(v);}))
      throw std::invalid_argument("invalid image embeddings or token span");
    for(size_t i=cursor;i<image.offset;++i){if(uint64_t(tokens[i])==image_id)throw std::invalid_argument("unbound image token");text(current++);}
    for(size_t i=0;i<count;++i)if(uint64_t(tokens[image.offset+i])!=image_id)throw std::invalid_argument("image span does not contain placeholder tokens");
    for(int y=0;y<gh/merge;++y)for(int x=0;x<gw/merge;++x){positions.time.push_back(current);positions.height.push_back(current+y);positions.width.push_back(current+x);}
    current+=std::max(gh/merge,gw/merge);cursor=image.offset+count;
  }
  for(size_t i=cursor;i<tokens.size();++i){if(uint64_t(tokens[i])==image_id)throw std::invalid_argument("unbound image token");text(current++);}
  positions.next_position=current;
  Impl::ImageInput image{images,std::move(positions)};
  return impl_->run(tokens,false,nullptr,&image);
}
std::vector<float> Qwen35ModelSession::decode(int32_t token) {
  return impl_->run({token}, true);
}
void Qwen35ModelSession::reset() {
  std::lock_guard<std::mutex> lock(impl_->mutex);
  impl_->check_device();
  for(const auto& allocation:impl_->allocations)
    if(cuda_allocation_ledger().state(allocation.id)==CudaAllocationLedger::State::QUARANTINED)
      throw std::runtime_error("quarantined model session cannot reset");
  impl_->usable = false;
  impl_->stack->reset();
  impl_->multimodal_positioning = false;
  impl_->next_rope_position = 0;
  impl_->usable = true;
}
int Qwen35ModelSession::length() const {
  std::lock_guard<std::mutex> lock(impl_->mutex);
  return impl_->stack->length();
}
uint64_t Qwen35ModelSession::allocated_bytes() const { return impl_->used; }
std::vector<size_t> Qwen35ModelSession::cache_layer_slots() const { return impl_->cache_slots; }
double Qwen35ModelSession::checkpoint_seconds() const { return impl_->checkpoint_time; }
double Qwen35ModelSession::binding_seconds() const { return impl_->binding_time; }

}
