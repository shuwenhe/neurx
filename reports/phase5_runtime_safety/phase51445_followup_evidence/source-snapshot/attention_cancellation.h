#pragma once

namespace neurx::cuda::hybrid {
// The synchronous model invocation and its attention operations run on the
// request thread. A nested scope restores its caller's cancellation check.
struct AttentionCancellationHook { void (*check)(void*) = nullptr; void* context = nullptr; };
inline thread_local AttentionCancellationHook attention_cancellation_hook{};
inline void check_attention_cancellation() {
  if (attention_cancellation_hook.check)
    attention_cancellation_hook.check(attention_cancellation_hook.context);
}
class ScopedAttentionCancellation {
 public:
  template<class Check> explicit ScopedAttentionCancellation(Check& check)
      : previous_(attention_cancellation_hook) {
    attention_cancellation_hook = {[](void* p) { (*static_cast<Check*>(p))(); }, &check};
  }
  ScopedAttentionCancellation(const ScopedAttentionCancellation&) = delete;
  ScopedAttentionCancellation& operator=(const ScopedAttentionCancellation&) = delete;
  ~ScopedAttentionCancellation() { attention_cancellation_hook = previous_; }
 private:
  AttentionCancellationHook previous_;
};
}
