#include "qwen35_model_session.h"
#include "qwen35_cache_capacity.h"
#include "hybrid_complete_stack.h"
#include "hybrid_layer_ops.cuh"
#include "qwen35_real_layer.h"

#include <cuda_bf16.h>
#include <algorithm>
#include <cmath>
#include <chrono>
#include <limits>
#include <mutex>
#include <sstream>
#include <stdexcept>

namespace neurx::cuda::hybrid {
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
  uint64_t used = 0;
  bool usable = true;
  mutable std::mutex mutex;
  std::unique_ptr<CompleteDecoderStack> stack;
  std::vector<size_t> cache_slots;
  float *input = nullptr, *normalized = nullptr, *scale = nullptr, *logits = nullptr;
  __nv_bfloat16 *activation = nullptr, *head = nullptr;

  Impl(const std::string& directory, int capacity, int max_chunk)
      : checkpoint(runtime::model::Qwen35CheckpointBinding::open(directory)),
        context(capacity), chunk(max_chunk) {
    check(cudaGetDevice(&device));
  }

  ~Impl() {
    int previous = device;
    cudaGetDevice(&previous);
    cudaSetDevice(device);
    stack.reset();
    for (void* ptr : {static_cast<void*>(input), static_cast<void*>(normalized),
                      static_cast<void*>(scale), static_cast<void*>(logits),
                      static_cast<void*>(activation), static_cast<void*>(head)})
      if (ptr) cudaFree(ptr);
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
    check(cudaMalloc(&ptr, bytes));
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

    auto norm = read_qwen35_bf16(checkpoint.final_norm());
    for (float& value : norm) value += 1.0f;
    check(cudaMemcpy(scale, norm.data(), norm.size() * sizeof(float), cudaMemcpyHostToDevice));

    constexpr int tile_rows = 1024;
    std::vector<uint16_t> staging(size_t(std::min(vocab, tile_rows)) * hidden);
    for (int first = 0; first < vocab;) {
      const int rows = std::min(tile_rows, vocab - first);
      const auto slice = checkpoint.lm_head_rows(first, rows);
      slice.copy(0, staging.data(), slice.size());
      check(cudaMemcpy(head + size_t(first) * hidden, staging.data(), slice.size(), cudaMemcpyHostToDevice));
      first += rows;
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

  std::vector<float> run(const std::vector<int32_t>& tokens, bool decode,
                         std::vector<std::vector<float>>* trace = nullptr) {
    std::lock_guard<std::mutex> lock(mutex);
    check_device();
    if (!usable) throw std::runtime_error("Qwen model session requires reset");
    if (decode && stack->length() == 0) throw std::logic_error("Qwen decode requires prefill");
    if (tokens.empty() || tokens.size() > size_t(context - stack->length()))
      throw std::invalid_argument("Qwen input exceeds session context or is empty");
    for (const int32_t token : tokens)
      if (token < 0 || token >= vocab) throw std::out_of_range("Qwen token ID out of range");

    usable = false;
    CompleteStackTrace state;
    for (size_t first = 0; first < tokens.size();) {
      const size_t rows = std::min(size_t(chunk), tokens.size() - first);
      std::vector<float> embedded;
      embedded.reserve(rows * hidden);
      for (size_t i = 0; i < rows; ++i) {
        const auto row = read_qwen35_bf16(checkpoint.embedding_row(tokens[first + i]));
        embedded.insert(embedded.end(), row.begin(), row.end());
      }
      const bool trace_chunk = trace && first + rows == tokens.size();
      state = decode ? stack->decode(embedded) : stack->prefill(embedded, trace_chunk);
      first += rows;
    }
    check(cudaMemcpy(input, state.output.data() + state.output.size() - hidden,
                     size_t(hidden) * sizeof(float), cudaMemcpyHostToDevice));
    layer_ops::rms_norm<<<1, 1>>>(input, scale, normalized, 1, hidden, checkpoint.config().rms_epsilon);
    check(cudaGetLastError());
    cast_hidden<<<layer_ops::blocks(hidden), 256>>>(normalized, activation, hidden);
    check(cudaGetLastError());
    launch_router_bf16(activation, head, logits, 1, hidden, vocab, nullptr);

    std::vector<float> result(vocab);
    check(cudaMemcpy(result.data(), logits, result.size() * sizeof(float), cudaMemcpyDeviceToHost));
    for (float& value : result) value = __bfloat162float(__float2bfloat16_rn(value));
    if (!std::all_of(result.begin(), result.end(), [](float value) { return std::isfinite(value); }))
      throw std::runtime_error("nonfinite Qwen logits");
    if (trace) *trace = std::move(state.layer_outputs);
    usable = true;
    return result;
  }
};

Qwen35ModelSession::Qwen35ModelSession(const std::string& directory, int context, int chunk,
                                       uint64_t budget, uint64_t headroom, uint64_t cache_budget)
    : impl_(std::make_unique<Impl>(directory, context, chunk)) {
  impl_->initialize(budget, headroom, cache_budget);
}
Qwen35ModelSession::~Qwen35ModelSession() = default;

const runtime::model::HybridDecoderConfig& Qwen35ModelSession::config() const {
  return impl_->checkpoint.config();
}
std::vector<float> Qwen35ModelSession::prefill(const std::vector<int32_t>& tokens,
                                               std::vector<std::vector<float>>* trace) {
  return impl_->run(tokens, false, trace);
}
std::vector<float> Qwen35ModelSession::decode(int32_t token) {
  return impl_->run({token}, true);
}
void Qwen35ModelSession::reset() {
  std::lock_guard<std::mutex> lock(impl_->mutex);
  impl_->check_device();
  impl_->usable = false;
  impl_->stack->reset();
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
