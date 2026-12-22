#pragma once
#include <stdexcept>

namespace neurx::cuda::hybrid {
// The synchronous model invocation and its attention operations run on the
// request thread. A nested scope restores its caller's cancellation check.
struct AttentionCancellationHook { void (*check)(void*) = nullptr; void* context = nullptr; void (*authorize)(void*) = nullptr; void* authorization_context = nullptr; };
inline thread_local AttentionCancellationHook attention_cancellation_hook{};
inline void check_attention_cancellation() {
#ifdef NEURX_PRODUCTION_LEDGER_ENFORCEMENT
  if (!attention_cancellation_hook.check || !attention_cancellation_hook.authorize)
    throw std::logic_error("attention cancellation scope unavailable");
#endif
  if (attention_cancellation_hook.check)
    attention_cancellation_hook.check(attention_cancellation_hook.context);
}
// A scoped request with no authorizer must fail closed, rather than silently
// reverting to the previous check-then-submit race.
inline void authorize_attention_submission() {
  if (attention_cancellation_hook.authorize)
    attention_cancellation_hook.authorize(attention_cancellation_hook.authorization_context);
#ifdef NEURX_PRODUCTION_LEDGER_ENFORCEMENT
  else
    throw std::logic_error("attention submission authorization unavailable");
#else
  else if (attention_cancellation_hook.check)
    throw std::logic_error("attention submission authorization unavailable");
#endif
}
class ScopedAttentionCancellation {
 public:
  template<class Check> explicit ScopedAttentionCancellation(Check& check)
      : previous_(attention_cancellation_hook) {
    attention_cancellation_hook = {[](void* p) { (*static_cast<Check*>(p))(); }, &check, nullptr, nullptr};
  }
  template<class Check,class Authorize> ScopedAttentionCancellation(Check& check, Authorize& authorize)
      : previous_(attention_cancellation_hook) {
    attention_cancellation_hook = {[](void* p) { (*static_cast<Check*>(p))(); }, &check,
                                   [](void* p) { (*static_cast<Authorize*>(p))(); }, &authorize};
  }
  ScopedAttentionCancellation(const ScopedAttentionCancellation&) = delete;
  ScopedAttentionCancellation& operator=(const ScopedAttentionCancellation&) = delete;
  ~ScopedAttentionCancellation() { attention_cancellation_hook = previous_; }
 private:
  AttentionCancellationHook previous_;
};
}
