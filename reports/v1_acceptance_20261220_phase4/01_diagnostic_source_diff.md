# Diagnostic source audit

The production gateway has no working-tree diff. The diagnostic gateway is compiled only by the separate build script, not the normal production build. The pre-existing test metrics and KV counters are visible below. The SSE diagnostic splits one production send into two sends, so network write boundaries differ: it is not behaviorally identical and cannot prove behavior under the exact production write operation. The worker-acquired hook pauses before the scheduler release guard is constructed; bounded release/disconnect is therefore essential. Hooks are not inside the scheduler at the queue-selection/ownership-transfer point.

The inherited `socketpair` is unnamed and has no filesystem socket permissions or listening endpoint; only processes holding/inheriting its descriptor can use it. This is not a security boundary against a same-UID process with process inspection/ptrace permissions or a privileged process. The one-byte hit reports no point or request ID; the parent identifies them from the environment configuration, not from the message itself. A timeout/disconnect resumes execution with a diagnostic on stderr.

## src/serving/native/openai_gateway.cpp → reports/v1_acceptance_20261220_phase4/diagnostic_gateway.cpp

```diff
--- src/serving/native/openai_gateway.cpp	2026-12-16 17:45:28.747867733 +0800
+++ reports/v1_acceptance_20261220_phase4/diagnostic_gateway.cpp	2026-12-17 11:43:00.696118907 +0800
@@ -1,3 +1,4 @@
+#include "barrier.h"
 #include "serving_socket.h"
 #include "request_scheduler.h"
 #include "../../../backend/platform/cuda/qwen35_model_session.h"
@@ -31,6 +32,7 @@
 #include <cstdio>
 #include <unistd.h>
 
+extern "C" { extern std::atomic<uint64_t> neurx_test_kv_live_bytes; extern std::atomic<uint64_t> neurx_test_kv_live_allocations; extern std::atomic<uint64_t> neurx_test_kv_free_failures; }
 using json = nlohmann::json;
 using neurx::cuda::hybrid::Qwen35ModelSession;
 using neurx::runtime::model::bpe_tokenizer;
@@ -545,9 +547,27 @@
     }})}};
     send_all(fd, http_response(200, "OK", "application/json", models.dump()));
   } else if (method == "GET" && target == "/metrics") {
+    // Test-only snapshot: no keys, IDs, or cross-tenant labels are exposed.
+    size_t test_registry_entries = 0, test_owner_entries = 0;
+    { std::lock_guard<std::mutex> registry_lock(runtime.requests_mutex);
+      test_registry_entries = runtime.requests.size();
+      for (const auto& item : runtime.requests) if (item.first.first == *owner) ++test_owner_entries;
+    }
+    int64_t test_cache_tokens = -1, test_model_bytes = -1;
+    { std::unique_lock<std::mutex> model_lock(runtime.model_mutex, std::try_to_lock);
+      if (!model_lock.owns_lock()) { test_cache_tokens = -2; test_model_bytes = -2; }
+      else if (runtime.model) { test_cache_tokens = runtime.model->length(); test_model_bytes = static_cast<int64_t>(runtime.model->allocated_bytes()); }
+    }
     std::lock_guard<std::mutex> lock(runtime.metrics.mutex);
     std::ostringstream metrics;
-    metrics << "neurx_requests_total " << runtime.metrics.requests_total << "\n"
+    metrics << "neurx_test_kv_free_failures " << neurx_test_kv_free_failures.load() << "\n"
+            << "neurx_test_kv_live_bytes " << neurx_test_kv_live_bytes.load() << "\n"
+            << "neurx_test_kv_live_allocations " << neurx_test_kv_live_allocations.load() << "\n"
+            << "neurx_test_registry_entries " << test_registry_entries << "\n"
+            << "neurx_test_owner_entries " << test_owner_entries << "\n"
+            << "neurx_test_model_cache_tokens " << test_cache_tokens << "\n"
+            << "neurx_test_model_allocated_bytes " << test_model_bytes << "\n"
+            << "neurx_requests_total " << runtime.metrics.requests_total << "\n"
             << "neurx_requests_failed_total " << runtime.metrics.requests_failed << "\n"
             << "neurx_cancelled_requests_total " << runtime.metrics.requests_cancelled << "\n"
             << "neurx_queue_wait_seconds_count " << runtime.metrics.queue_wait_count << "\n"
@@ -583,11 +603,12 @@
       send_all(fd, http_response(409, "Conflict", "application/json", openai_error("request id already active", "request_id_conflict", 409)));
       neurx_net_close(fd); return;
     }
-    struct Unregister { Runtime& runtime; std::shared_ptr<RequestContext> context; ~Unregister() { runtime.unregister_request(context); } } unregister{runtime,context};
+    struct Unregister { Runtime& runtime; std::shared_ptr<RequestContext> context; ~Unregister() { test_barrier("unregister", context->id); runtime.unregister_request(context); } } unregister{runtime,context};
     static std::atomic<uint64_t> sequence{0};
     const auto request_number = ++sequence;
     increment(runtime.metrics, runtime.metrics.requests_total);
     const auto queue_enter = std::chrono::steady_clock::now();
+    test_barrier("before_acquire", context->id);
     auto admission = runtime.scheduler.acquire(
         std::chrono::milliseconds(runtime.config.queue_timeout_ms),
         [fd, context] { return context->cancel_requested || neurx_net_has_error(fd) != 0; });
@@ -628,6 +649,7 @@
       neurx_net_close(fd);
       return;
     }
+    test_barrier("worker_acquired", context->id);
     struct Release { RequestScheduler& scheduler; ~Release() { scheduler.release(); } } release{runtime.scheduler};
     const auto queue_start = std::chrono::steady_clock::now();
     request_log("request=", request_number, " queue_enter_ms=",
@@ -647,6 +669,7 @@
       if (context->cancel_requested || neurx_net_has_error(fd)) throw RequestCancelled();
     };
     auto complete = [&runtime, context] {
+      test_barrier("terminal", context->id);
       if (!runtime.complete_request(context)) throw RequestCancelled();
     };
     auto finish_cancel = [&] {
@@ -765,7 +788,9 @@
             if (stopped) { finish_reason = "stop"; break; }
             json chunk{{"id",id},{"object","chat.completion.chunk"},{"created",created},{"model",model},
                        {"choices",json::array({{{"index",0},{"delta",{{"content",piece}}},{"finish_reason",nullptr}}})}};
+            test_barrier("before_token", context->id);
             send_all(fd, "data: " + chunk.dump() + "\n\n");
+            test_barrier("after_token", context->id);
             if (step + 1 < max_tokens) logits = runtime.model->decode(token);
           }
           if (generated.size() >= static_cast<size_t>(max_tokens) && finish_reason == "stop")
@@ -774,7 +799,11 @@
           complete();
           json final_chunk{{"id",id},{"object","chat.completion.chunk"},{"created",created},{"model",model},
                            {"choices",json::array({{{"index",0},{"delta",json::object()},{"finish_reason",finish_reason}}})}};
-          send_all(fd, "data: " + final_chunk.dump() + "\n\ndata: [DONE]\n\n");
+          test_barrier("before_final", context->id);
+          send_all(fd, "data: " + final_chunk.dump() + "\n\n");
+          test_barrier("before_done", context->id);
+          send_all(fd, "data: [DONE]\n\n");
+          test_barrier("after_done", context->id);
         } else {
           for (int step = 0; step < max_tokens; ++step) {
             check_cancelled();

```

## backend/platform/cuda/hybrid_attention_cuda.cu → reports/v1_acceptance_20261218_runtime_safety/diagnostic_attention_release.cu

```diff
--- backend/platform/cuda/hybrid_attention_cuda.cu	2026-12-14 13:26:23.681684555 +0800
+++ reports/v1_acceptance_20261218_runtime_safety/diagnostic_attention_release.cu	2026-12-17 10:57:12.086970836 +0800
@@ -9,6 +9,10 @@
 #include <stdexcept>
 #include <string>
 #include <algorithm>
+#include <atomic>
+#include <cstdio>
+extern "C" { std::atomic<uint64_t> neurx_test_kv_live_bytes{0}; std::atomic<uint64_t> neurx_test_kv_live_allocations{0}; std::atomic<uint64_t> neurx_test_kv_free_failures{0}; }
+namespace { struct KVExitReport { ~KVExitReport() { std::fprintf(stderr, "test_kv_final_bytes=%llu test_kv_final_allocations=%llu test_kv_free_failures=%llu\n", (unsigned long long)neurx_test_kv_live_bytes.load(), (unsigned long long)neurx_test_kv_live_allocations.load(), (unsigned long long)neurx_test_kv_free_failures.load()); } } kv_exit_report; }
 namespace neurx::cuda::hybrid {
 namespace {
 void check(cudaError_t e){if(e!=cudaSuccess)throw std::runtime_error(cudaGetErrorString(e));}
@@ -17,12 +21,12 @@
 int blocks(int n){return (n+255)/256;}
 }
 struct FullAttentionSession::Impl {
-  AttentionConfig c;uint64_t budget,headroom,used=0;int past=0;bool valid=true;
+  AttentionConfig c;uint64_t budget,headroom,used=0,kv_bytes=0;int past=0;bool valid=true;
   int device=0;std::mutex mutex;std::vector<float*> allocations;
   float *wq=nullptr,*wk=nullptr,*wv=nullptr,*wo=nullptr,*qn=nullptr,*kn=nullptr;
   float *x=nullptr,*qg=nullptr,*q=nullptr,*gate=nullptr,*k=nullptr,*v=nullptr,*att=nullptr,*out=nullptr,*keys=nullptr,*values=nullptr;
   Impl(AttentionConfig config,uint64_t b,uint64_t h):c(config),budget(b),headroom(h){check(cudaGetDevice(&device));}
-  ~Impl(){int previous=0;cudaGetDevice(&previous);cudaSetDevice(device);for(auto p:allocations)cudaFree(p);cudaSetDevice(previous);}
+  ~Impl(){int previous=0;cudaGetDevice(&previous);cudaSetDevice(device);for(auto p:allocations){auto status=cudaFree(p);if(kv_bytes&&(p==keys||p==values)){if(status==cudaSuccess){neurx_test_kv_live_bytes.fetch_sub(kv_bytes/2);neurx_test_kv_live_allocations.fetch_sub(1);}else neurx_test_kv_free_failures.fetch_add(1);}}cudaSetDevice(previous);}
   float* alloc(uint64_t count){
     uint64_t bytes=mul(count,sizeof(float));size_t free=0,total=0;check(cudaMemGetInfo(&free,&total));
     if(bytes>budget-used||headroom>free||bytes>free-headroom)throw std::runtime_error("GPU memory admission rejected");
@@ -49,6 +53,7 @@
   s.wq=s.weight(w.qg,mul(c.hidden,2*qw));s.wk=s.weight(w.k,mul(c.hidden,kw));s.wv=s.weight(w.v,mul(c.hidden,kw));s.wo=s.weight(w.o,mul(c.hidden,qw));
   s.qn=s.weight(w.qnorm,c.head_dim);s.kn=s.weight(w.knorm,c.head_dim);
   s.keys=s.alloc(mul(c.context,kw));s.values=s.alloc(mul(c.context,kw));
+  s.kv_bytes=uint64_t(2)*mul(c.context,kw)*sizeof(float);neurx_test_kv_live_bytes.fetch_add(s.kv_bytes);neurx_test_kv_live_allocations.fetch_add(2);
   s.x=s.alloc(mul(c.max_chunk,c.hidden));s.qg=s.alloc(mul(c.max_chunk,2*qw));
   s.q=s.alloc(mul(c.max_chunk,qw));s.gate=s.alloc(mul(c.max_chunk,qw));s.k=s.alloc(mul(c.max_chunk,kw));s.v=s.alloc(mul(c.max_chunk,kw));
   s.att=s.alloc(mul(c.max_chunk,qw));s.out=s.alloc(mul(c.max_chunk,c.hidden));

```

