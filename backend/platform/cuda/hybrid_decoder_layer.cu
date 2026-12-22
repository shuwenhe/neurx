#include "hybrid_decoder_layer.h"
#include <cuda_bf16.h>

#include <cuda_runtime.h>

#include <cmath>
#include <mutex>
#include <stdexcept>
#include <variant>

#include "hf_decoder_kernels.cuh"  // neurx::cuda::kernels::rms_norm, add_in_place, blocks
#include "hybrid_mixer_state.h"    // MixerState unified DeltaNet/FullAttention dispatch
#include "cuda_resource_use.cuh"
#include "attention_cancellation.h"

namespace neurx::cuda::hybrid {
#ifdef NEURX_TEST_FAILURE_INJECTION
static uintptr_t phase51449_decoder_owner = 0;
static void* phase51449_decoder_allocations[4]{};
uintptr_t neurx_test_last_decoder_ledger_owner() { return phase51449_decoder_owner; }
void* neurx_test_last_decoder_allocation(int i) { return i>=0 && i<4 ? phase51449_decoder_allocations[i] : nullptr; }
#endif
namespace {
void check(cudaError_t error) {
  if (error != cudaSuccess) throw std::runtime_error(cudaGetErrorString(error));
}
void finite(const std::vector<float>& values) {
  for (float value : values)
    if (!std::isfinite(value)) throw std::invalid_argument("nonfinite tensor");
}
const std::vector<float>& mixer_output(const MixerTrace& trace) {
  return std::visit([](const auto& inner) -> const std::vector<float>& { return inner.output; },
                    trace);
}
}  // namespace

struct HybridDecoderLayer::Impl {
  MixerState mixer;
  uint64_t owner;
  int hidden;
  int max_rows;
  float epsilon;
  bool bf16;
  int device = 0;
  uint64_t used = 0;
  std::mutex mutex;
  float* weight = nullptr;
  float* x = nullptr;
  float* normed = nullptr;
  float* out = nullptr;
  struct Allocation { float* pointer; CudaAllocationLedger::Id id; };
  std::vector<Allocation> allocations;
  uintptr_t ledger_owner() const { return reinterpret_cast<uintptr_t>(this); }

  Impl(MixerState mixer_state, const std::vector<float>& layernorm, int hidden_size,
       int rows, double eps, uint64_t owner_id, bool round_bf16 = false)
      : mixer(std::move(mixer_state)),
        owner(owner_id),
        hidden(hidden_size),
        max_rows(rows),
        epsilon(float(eps)), bf16(round_bf16) {
    if (hidden <= 0 || max_rows <= 0) throw std::invalid_argument("invalid layer dimensions");
    if (!owner) throw std::invalid_argument("layer owner must be nonzero");
    if (!std::isfinite(epsilon) || epsilon <= 0.0F)
      throw std::invalid_argument("invalid layer epsilon");
    if (layernorm.size() != size_t(hidden))
      throw std::invalid_argument("input_layernorm shape mismatch");
    finite(layernorm);
    check(cudaGetDevice(&device));
    try {
      weight = allocate(hidden);
      x = allocate(uint64_t(max_rows) * hidden);
      normed = allocate(uint64_t(max_rows) * hidden);
      out = allocate(uint64_t(max_rows) * hidden);
#ifdef NEURX_TEST_FAILURE_INJECTION
      phase51449_decoder_owner = reinterpret_cast<uintptr_t>(this);
      phase51449_decoder_allocations[0]=weight; phase51449_decoder_allocations[1]=x;
      phase51449_decoder_allocations[2]=normed; phase51449_decoder_allocations[3]=out;
#endif
      CudaResourceUse upload(cuda_allocation_ledger(), allocation_id(weight), ledger_owner(), weight,
                             device, nullptr, false, CudaAllocationLedger::AccessMode::WRITE);
      upload.submit_scoped([&](CudaScopedAccess& access) {
        access.launch([&](void* pointer,cudaStream_t) {
          check(cudaMemcpy(pointer, layernorm.data(), hidden * sizeof(float), cudaMemcpyHostToDevice));
        });
      });
      upload.complete();
    } catch (...) {
      release_all();
      throw;
    }
  }
  ~Impl() { release_all(); }
  void release_all() noexcept {
    int previous = 0;
    if (cudaGetDevice(&previous)!=cudaSuccess || cudaSetDevice(device)!=cudaSuccess) {
      for (const auto& a:allocations) try { cuda_allocation_ledger().quarantine(a.id,ledger_owner(),"decoder device selection failed"); } catch (...) {}
      return;
    }
    for (const auto& a:allocations) {
      bool released=false;
      try { released=cuda_allocation_ledger().release(a.id,ledger_owner(),[&]{return cudaFree(a.pointer)==cudaSuccess;}); }
      catch (...) {}
      if (!released) try { cuda_allocation_ledger().quarantine(a.id,ledger_owner(),"decoder release denied or failed"); } catch (...) {}
    }
    cudaSetDevice(previous);
  }
  CudaAllocationLedger::Id allocation_id(float* pointer) const {
    for (const auto& a:allocations) if(a.pointer==pointer) return a.id;
    throw std::logic_error("decoder allocation not enrolled");
  }
  float* allocate(uint64_t count) {
    float* pointer = nullptr;
    check(cudaMalloc(&pointer, count * sizeof(float)));
    CudaAllocationLedger::Id id=0;
    try { id=cuda_allocation_ledger().register_allocation(reinterpret_cast<uintptr_t>(pointer),ledger_owner(),device,count*sizeof(float),true); }
    catch (...) { throw std::runtime_error("decoder registration failed; allocation retained"); }
    if (!id) throw std::runtime_error("decoder registration denied; allocation retained");
    try { allocations.push_back({pointer,id}); }
    catch (...) { try { cuda_allocation_ledger().quarantine(id,ledger_owner(),"decoder bookkeeping failed"); } catch (...) {} throw; }
    CudaResourceUse initial(cuda_allocation_ledger(),id,ledger_owner(),pointer,device,nullptr,false,CudaAllocationLedger::AccessMode::WRITE);
    initial.submit_scoped([](CudaScopedAccess&){});
    initial.complete();
    used += count * sizeof(float);
    return pointer;
  }
  void same_device() {
    int current = 0;
    check(cudaGetDevice(&current));
    if (current != device) throw std::runtime_error("layer device mismatch");
  }
};

HybridDecoderLayer::HybridDecoderLayer(std::unique_ptr<FullAttentionSession> mixer,
                                       const std::vector<float>& input_layernorm, int hidden,
                                       int max_rows, double epsilon, uint64_t owner, bool bf16)
    : impl_(std::make_unique<Impl>(MixerState(std::move(mixer), owner), input_layernorm, hidden,
                                   max_rows, epsilon, owner, bf16)) {}

HybridDecoderLayer::HybridDecoderLayer(std::unique_ptr<DeltaNetSession> mixer,
                                       const std::vector<float>& input_layernorm, int hidden,
                                       int max_rows, double epsilon, uint64_t owner)
    : impl_(std::make_unique<Impl>(MixerState(std::move(mixer), owner), input_layernorm, hidden,
                                   max_rows, epsilon, owner)) {}

HybridDecoderLayer::HybridDecoderLayer(std::unique_ptr<DeltaNetBF16Session> mixer,
                                       const std::vector<float>& input_layernorm, int hidden,
                                       int max_rows, double epsilon, uint64_t owner)
    : impl_(std::make_unique<Impl>(MixerState(std::move(mixer), owner), input_layernorm, hidden,
                                   max_rows, epsilon, owner, true)) {}

HybridDecoderLayer::~HybridDecoderLayer() = default;

neurx::runtime::model::MixerKind HybridDecoderLayer::kind() const {
  return impl_->mixer.kind(impl_->owner);
}
int HybridDecoderLayer::length() const {
  std::lock_guard<std::mutex> lock(impl_->mutex);
  return impl_->mixer.length(impl_->owner);
}
void HybridDecoderLayer::reset() {
  std::lock_guard<std::mutex> lock(impl_->mutex);
  for (const auto& allocation:impl_->allocations)
    if (cuda_allocation_ledger().state(allocation.id)==CudaAllocationLedger::State::QUARANTINED)
      throw std::runtime_error("quarantined decoder cannot reset");
  impl_->mixer.reset(impl_->owner);
}
uint64_t HybridDecoderLayer::allocated_bytes() const {
  return impl_->used + impl_->mixer.allocated_bytes(impl_->owner);
}

DecoderLayerTrace HybridDecoderLayer::forward(const std::vector<float>& input, int position,
                                              bool trace, const Qwen35MropePositions* positions) {
  auto& s = *impl_;
  std::lock_guard<std::mutex> lock(s.mutex);
  s.same_device();
  if (input.empty() || input.size() % s.hidden) throw std::invalid_argument("input shape mismatch");
  int rows = int(input.size() / s.hidden);
  if (rows > s.max_rows) throw std::invalid_argument("row count exceeds layer capacity");
  finite(input);
  using Mode=CudaAllocationLedger::AccessMode;
  using Request=CudaResourceTransaction::Request;
  const auto request=[&](float* p,Mode mode) -> Request {
    return {s.allocation_id(p),s.ledger_owner(),p,mode};
  };
  const auto run=[&](std::initializer_list<Request> requests,auto&& submit) {
    check_attention_cancellation();
    CudaResourceTransaction transaction(cuda_allocation_ledger(),s.device,nullptr,requests);
    check_attention_cancellation();
    authorize_attention_submission();
    transaction.submit([&](CudaScopedGroupAccess& access) {
      submit(access);
      check(cudaGetLastError());
    });
    transaction.complete();
  };

  // residual path keeps the raw input on device; RMSNorm feeds the mixer.
  run({request(s.x,Mode::WRITE),request(s.weight,Mode::READ),request(s.normed,Mode::WRITE)},
      [&](CudaScopedGroupAccess& access) { access.launch([&](void* const* p,cudaStream_t stream) {
        check(cudaMemcpy(p[0],input.data(),input.size()*sizeof(float),cudaMemcpyHostToDevice));
        neurx::cuda::kernels::rms_norm<<<neurx::cuda::kernels::blocks(rows),256,0,stream>>>(
            static_cast<float*>(p[0]),static_cast<float*>(p[1]),static_cast<float*>(p[2]),rows,s.hidden,s.epsilon);
      }); });

  std::vector<float> normed(input.size());
  run({request(s.normed,Mode::READ)},[&](CudaScopedGroupAccess& access) { access.launch([&](void* const* p,cudaStream_t) {
    check(cudaMemcpy(normed.data(),p[0],input.size()*sizeof(float),cudaMemcpyDeviceToHost));
  }); });
  if (s.bf16) for (float& v : normed) v = __bfloat162float(__float2bfloat16_rn(v));
  finite(normed);

  // Unified dispatch: the same call drives DeltaNet or Full Attention.
  MixerTrace mixed = s.mixer.forward(normed, position, s.owner, trace, positions);
  const std::vector<float>& mixer = mixer_output(mixed);
  if (mixer.size() != input.size()) throw std::runtime_error("mixer output shape mismatch");

  run({request(s.out,Mode::WRITE),request(s.x,Mode::READ)},[&](CudaScopedGroupAccess& access) { access.launch([&](void* const* p,cudaStream_t stream) {
    check(cudaMemcpy(p[0],mixer.data(),input.size()*sizeof(float),cudaMemcpyHostToDevice));
    neurx::cuda::kernels::add_in_place<<<neurx::cuda::kernels::blocks(rows*s.hidden),256,0,stream>>>(
        static_cast<float*>(p[0]),static_cast<float*>(p[1]),rows*s.hidden);
  }); });

  DecoderLayerTrace result;
  result.output.resize(input.size());
  run({request(s.out,Mode::READ)},[&](CudaScopedGroupAccess& access) { access.launch([&](void* const* p,cudaStream_t) {
    check(cudaMemcpy(result.output.data(),p[0],input.size()*sizeof(float),cudaMemcpyDeviceToHost));
  }); });
  if (s.bf16) for (float& v : result.output) v = __bfloat162float(__float2bfloat16_rn(v));
  finite(result.output);
  if (trace) {
    result.normed = std::move(normed);
    result.mixer = mixer;
  }
  return result;
}
}  // namespace neurx::cuda::hybrid
