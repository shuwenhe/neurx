#include "hybrid_moe_layer.h"
#include <cuda_bf16.h>

#include <cuda_runtime.h>

#include <cmath>
#include <mutex>
#include <stdexcept>

#include "hybrid_layer_ops.cuh"  // internal-linkage rms_norm, add_in_place, blocks
#include "cuda_resource_use.cuh"
#include "attention_cancellation.h"

namespace neurx::cuda::hybrid {
#ifdef NEURX_TEST_FAILURE_INJECTION
static uintptr_t phase514410_moe_layer_owner = 0;
static void* phase514410_moe_layer_allocations[4]{};
uintptr_t neurx_test_last_moe_layer_ledger_owner() { return phase514410_moe_layer_owner; }
void* neurx_test_last_moe_layer_allocation(int i) { return i>=0 && i<4 ? phase514410_moe_layer_allocations[i] : nullptr; }
#endif
namespace {
void check(cudaError_t error) {
  if (error != cudaSuccess) throw std::runtime_error(cudaGetErrorString(error));
}
void finite(const std::vector<float>& values) {
  for (float value : values)
    if (!std::isfinite(value)) throw std::invalid_argument("nonfinite tensor");
}
}  // namespace

struct MoEDecoderLayer::Impl {
  std::unique_ptr<MoESession> moe;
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

  Impl(std::unique_ptr<MoESession> session, const std::vector<float>& layernorm, int hidden_size,
       int rows, double eps, bool round_bf16)
      : moe(std::move(session)), hidden(hidden_size), max_rows(rows), epsilon(float(eps)), bf16(round_bf16) {
    if (!moe) throw std::invalid_argument("null MoE session");
    if (hidden <= 0 || max_rows <= 0) throw std::invalid_argument("invalid MoE layer dimensions");
    if (!std::isfinite(epsilon) || epsilon <= 0.0F)
      throw std::invalid_argument("invalid MoE layer epsilon");
    if (layernorm.size() != size_t(hidden))
      throw std::invalid_argument("post_attention_layernorm shape mismatch");
    finite(layernorm);
    check(cudaGetDevice(&device));
    try {
      weight = allocate(hidden);
      x = allocate(uint64_t(max_rows) * hidden);
      normed = allocate(uint64_t(max_rows) * hidden);
      out = allocate(uint64_t(max_rows) * hidden);
#ifdef NEURX_TEST_FAILURE_INJECTION
      phase514410_moe_layer_owner = reinterpret_cast<uintptr_t>(this);
      phase514410_moe_layer_allocations[0]=weight; phase514410_moe_layer_allocations[1]=x;
      phase514410_moe_layer_allocations[2]=normed; phase514410_moe_layer_allocations[3]=out;
#endif
      CudaResourceUse upload(cuda_allocation_ledger(), allocation_id(weight), ledger_owner(), weight,
                             device, nullptr, false, CudaAllocationLedger::AccessMode::WRITE);
      upload.submit_scoped([&](CudaScopedAccess& access) {
        access.launch([&](void* pointer, cudaStream_t) {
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
      for (const auto& a:allocations) try { cuda_allocation_ledger().quarantine(a.id,ledger_owner(),"MoE layer device selection failed"); } catch (...) {}
      return;
    }
    for (const auto& a:allocations) {
      bool released=false;
      try { released=cuda_allocation_ledger().release(a.id,ledger_owner(),[&]{return cudaFree(a.pointer)==cudaSuccess;}); }
      catch (...) {}
      if (!released) try { cuda_allocation_ledger().quarantine(a.id,ledger_owner(),"MoE layer release denied or failed"); } catch (...) {}
    }
    cudaSetDevice(previous);
  }
  CudaAllocationLedger::Id allocation_id(float* pointer) const {
    for (const auto& a:allocations) if(a.pointer==pointer) return a.id;
    throw std::logic_error("MoE layer allocation not enrolled");
  }
  float* allocate(uint64_t count) {
    float* pointer = nullptr;
    check(cudaMalloc(&pointer, count * sizeof(float)));
    CudaAllocationLedger::Id id=0;
    try { id=cuda_allocation_ledger().register_allocation(reinterpret_cast<uintptr_t>(pointer),ledger_owner(),device,count*sizeof(float),true); }
    catch (...) { throw std::runtime_error("MoE layer registration failed; allocation retained"); }
    if (!id) throw std::runtime_error("MoE layer registration denied; allocation retained");
    try { allocations.push_back({pointer,id}); }
    catch (...) { try { cuda_allocation_ledger().quarantine(id,ledger_owner(),"MoE layer bookkeeping failed"); } catch (...) {} throw; }
    CudaResourceUse initial(cuda_allocation_ledger(),id,ledger_owner(),pointer,device,nullptr,false,CudaAllocationLedger::AccessMode::WRITE);
    initial.submit_scoped([](CudaScopedAccess&){});
    initial.complete();
    used += count * sizeof(float);
    return pointer;
  }
  void same_device() {
    int current = 0;
    check(cudaGetDevice(&current));
    if (current != device) throw std::runtime_error("MoE layer device mismatch");
  }
};

MoEDecoderLayer::MoEDecoderLayer(std::unique_ptr<MoESession> moe,
                                 const std::vector<float>& post_attention_ln, int hidden,
                                 int max_rows, double epsilon, bool bf16)
    : impl_(std::make_unique<Impl>(std::move(moe), post_attention_ln, hidden, max_rows, epsilon, bf16)) {}

MoEDecoderLayer::~MoEDecoderLayer() = default;

bool MoEDecoderLayer::try_enable_decode_cache(int entries) {
  return impl_->moe->try_enable_decode_cache(entries);
}
size_t MoEDecoderLayer::decode_cache_slots() const { return impl_->moe->decode_cache_slots(); }

uint64_t MoEDecoderLayer::allocated_bytes() const {
  return impl_->used + impl_->moe->allocated_bytes();
}

MoELayerTrace MoEDecoderLayer::forward(const std::vector<float>& input,
                                       const std::function<ExpertWeights(int32_t)>& expert_loader,
                                       bool trace) {
  auto& s = *impl_;
  std::lock_guard<std::mutex> lock(s.mutex);
  s.same_device();
  if (input.empty() || input.size() % s.hidden) throw std::invalid_argument("input shape mismatch");
  int rows = int(input.size() / s.hidden);
  if (rows > s.max_rows) throw std::invalid_argument("row count exceeds MoE layer capacity");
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

  // residual path keeps the raw input on device; RMSNorm feeds the MoE block.
  run({request(s.x,Mode::WRITE),request(s.weight,Mode::READ),request(s.normed,Mode::WRITE)},
      [&](CudaScopedGroupAccess& access) { access.launch([&](void* const* p,cudaStream_t stream) {
        check(cudaMemcpy(p[0],input.data(),input.size()*sizeof(float),cudaMemcpyHostToDevice));
        layer_ops::rms_norm<<<layer_ops::blocks(rows),256,0,stream>>>(
            static_cast<float*>(p[0]),static_cast<float*>(p[1]),static_cast<float*>(p[2]),rows,s.hidden,s.epsilon);
      }); });

  std::vector<float> normed(input.size());
  run({request(s.normed,Mode::READ)},[&](CudaScopedGroupAccess& access) { access.launch([&](void* const* p,cudaStream_t) {
    check(cudaMemcpy(normed.data(),p[0],input.size()*sizeof(float),cudaMemcpyDeviceToHost));
  }); });
  if (s.bf16) for (float& v : normed) v = __bfloat162float(__float2bfloat16_rn(v));
  finite(normed);

  MoETrace moe = s.moe->forward(normed, expert_loader, trace);
  if (moe.output.size() != input.size()) throw std::runtime_error("MoE output shape mismatch");

  run({request(s.out,Mode::WRITE),request(s.x,Mode::READ)},[&](CudaScopedGroupAccess& access) { access.launch([&](void* const* p,cudaStream_t stream) {
    check(cudaMemcpy(p[0],moe.output.data(),input.size()*sizeof(float),cudaMemcpyHostToDevice));
    layer_ops::add_in_place<<<layer_ops::blocks(rows*s.hidden),256,0,stream>>>(
        static_cast<float*>(p[0]),static_cast<float*>(p[1]),rows*s.hidden);
  }); });

  MoELayerTrace result;
  result.output.resize(input.size());
  run({request(s.out,Mode::READ)},[&](CudaScopedGroupAccess& access) { access.launch([&](void* const* p,cudaStream_t) {
    check(cudaMemcpy(result.output.data(),p[0],input.size()*sizeof(float),cudaMemcpyDeviceToHost));
  }); });
  if (s.bf16) for (float& v : result.output) v = __bfloat162float(__float2bfloat16_rn(v));
  finite(result.output);
  if (trace) {
    result.normed = std::move(normed);
    result.moe = std::move(moe.output);
  }
  return result;
}
}  // namespace neurx::cuda::hybrid
