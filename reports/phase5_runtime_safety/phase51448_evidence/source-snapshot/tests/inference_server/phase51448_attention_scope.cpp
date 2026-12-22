#include "../../backend/platform/cuda/attention_cancellation.h"
#include <iostream>
#include <stdexcept>
#include <thread>

int main() {
  using namespace neurx::cuda::hybrid;
  bool rejected = false;
  try { check_attention_cancellation(); }
  catch (const std::logic_error&) { rejected = true; }
  if (!rejected) { std::cerr << "FAIL unscoped production preparation\n"; return 4; }
  rejected = false;
  try { authorize_attention_submission(); }
  catch (const std::logic_error&) { rejected = true; }
  if (!rejected) { std::cerr << "FAIL unscoped production authorization\n"; return 1; }
  int checked = 0, authorized = 0;
  auto check = [&] { ++checked; };
  auto authorize = [&] { ++authorized; };
  {
    ScopedAttentionCancellation scope(check, authorize);
    check_attention_cancellation();
    authorize_attention_submission();
    bool thread_rejected = false;
    std::thread other([&] {
      try { check_attention_cancellation(); }
      catch (const std::logic_error&) { thread_rejected = true; }
    });
    other.join();
    if (!thread_rejected) return 5;
  }
  if (checked != 1 || authorized != 1) return 2;
  rejected = false;
  try { authorize_attention_submission(); }
  catch (const std::logic_error&) { rejected = true; }
  if (!rejected) return 3;
  std::cout << "PASS production denies missing scope and restores it after scoped authorization\n";
}
