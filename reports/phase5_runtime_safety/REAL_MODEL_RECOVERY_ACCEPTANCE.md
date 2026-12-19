# Real-model recovery acceptance

Implemented: PENDING. Unit tested: PASS (scoped). Production integration tested: PASS (scoped). Real-model tested: PASS (scoped). GPU validated: PENDING. Production accepted: PENDING.

The following historical runs used production binary `33604d28...` and test binary `b3f7f171...`; final source and hardware identities are in `BINARY_PROVENANCE.md`. Commands, each exit 0:

```sh
python3 tests/inference_server/phase53_reset_failure.py artifact/build/serving_native/neurx_serve_phase53_injection /app/shuwen/model/Qwen3.6-35B-A3B reports/phase5_runtime_safety/phase53_injection_queue_server.log
python3 tests/inference_server/phase52_model_cancellation.py artifact/build/serving_native/neurx_serve /app/shuwen/model/Qwen3.6-35B-A3B reports/phase5_runtime_safety/phase53_production_server.log
python3 tests/inference_server/phase53_decode_cancel.py artifact/build/serving_native/neurx_serve /app/shuwen/model/Qwen3.6-35B-A3B reports/phase5_runtime_safety/phase53_decode_server.log
```

Raw stdout is in the corresponding `*_probe.log` files. The test-only server PID 184522 produced a real token, injected failure before cancellation reset, quarantined the session, failed the request and rejected queued and subsequent requests, then exited 0. A fresh production process PID 185328 returned `hello`, streamed a token, cancelled successfully and returned `hello` in the same process, then exited 0. Production probe PID 183572 separately returned four `hello` responses and cancelled one request. Injected failure is not an actual CUDA hardware error. The restart reloads model weights and does not prove in-process recovery. GPU before/after snapshots are in logs; peak and allocation-level reclamation are not established.

Final binary evidence: `phase53_verified_nonstream_probe.log` and `phase53_verified_release_probe.log` cover test-only reset and logical-reference-release failure; `phase53_verified_production_probe.log` covers four `hello` responses and normal cancellation; `phase53_verified_tcp_probe.log` covers scoped RST/half-close; `phase53_verified_decode_probe.log` covers streamed-token cancellation and same-process `hello` recovery. Each command exited 0. The two final binary hashes are in `phase53_verified_binaries.sha256`. Exact commands for failure injections are in `FAILURE_INJECTION_TESTS.md`; the production commands use `phase52_model_cancellation.py`, `phase52_tcp_model.py`, and `phase53_decode_cancel.py`, each with `artifact/build/serving_native/neurx_serve`, model `/app/shuwen/model/Qwen3.6-35B-A3B`, and the corresponding `phase53_verified_*_server.log` as arguments.

Final production commands, each exit 0:

```sh
python3 tests/inference_server/phase52_model_cancellation.py artifact/build/serving_native/neurx_serve /app/shuwen/model/Qwen3.6-35B-A3B reports/phase5_runtime_safety/phase53_verified_production_server.log > reports/phase5_runtime_safety/phase53_verified_production_probe.log 2>&1
python3 tests/inference_server/phase52_tcp_model.py artifact/build/serving_native/neurx_serve /app/shuwen/model/Qwen3.6-35B-A3B reports/phase5_runtime_safety/phase53_verified_tcp_server.log > reports/phase5_runtime_safety/phase53_verified_tcp_probe.log 2>&1
python3 tests/inference_server/phase53_decode_cancel.py artifact/build/serving_native/neurx_serve /app/shuwen/model/Qwen3.6-35B-A3B reports/phase5_runtime_safety/phase53_verified_decode_server.log > reports/phase5_runtime_safety/phase53_verified_decode_probe.log 2>&1
```

The decode probe ran while a separate minimal sanitizer smoke program briefly used the GPU; the production probe still passed, but its GPU memory snapshots are not exclusive or peak measurements.
