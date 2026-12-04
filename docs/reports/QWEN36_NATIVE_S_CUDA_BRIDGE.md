# Native S-to-CUDA bridge investigation — PARTIAL

2026-12-04; starting NeurX branch `main`, HEAD `fdf3846c0b471965f9472e6f43f14b2ae47dfe20`. Initial worktree contained prior Phase 4 report changes (`git status --short`, `git diff --stat`, `git diff --check` recorded at start); preserved. No branch switch, commit, push or S repository modifications. Linux x86-64, Intel i5-12400F, 31 GiB RAM, RTX 4060 Ti 16,380 MiB, NVIDIA driver 580.159.03, nvcc 12.0.140; S compiler `dev-707737655` (source revision `7077376555947812469d84d8d28abdc989bea46a`).

## Failure stage and options

The native S control program compiles and executes as a statically linked x86-64 ELF. `native_call.s` fails `--emit-native-object` with `unresolved external function: main.neurx_cuda_init`. The failure occurs in `/app/shuwen/s/src/cmd/compile/internal/codegen/amd64_program.s` `emit_function_ssa_amd64`: the backend rejects external functions before object output, so the system linker and dynamic loader are never reached. `extern "libc:symbol"` syntax and external metadata exist; declaration syntax alone does not prove generated ABI calls. AMD64 code generation uses a native syscall-based runtime; the seed hosted runtime's `dlsym(RTLD_DEFAULT, ...)` is a different execution path and is not native S acceptance evidence. Existing NeurX S declarations such as `src/runtime/device/device_abi.s` likewise do not demonstrate callable native FFI.

| Option | Assessment and consequences |
|---|---|
| A: direct native S external call | **FAIL in installed compiler** at codegen. Needs external call lowering, C calling convention, symbol relocations and object/link tests; S scalar/pointer/string layout and error conventions must be defined before calling CUDA. |
| B: native S linked shared C ABI | C shared library builds and exports tested symbols, but S compiler emits no external-call object. Native executable startup/linker integration and loader/relocations must be proven. C owns device allocations; S would own host inputs and lifecycle. |
| C: dynamic loading | Native **C** `dlopen`/`dlsym` test executes CUDA successfully; this does not demonstrate native S dynamic loading. Native S needs a supported call or loader intrinsic and correct pointer/call ABI; hosted seed `dlsym` is not evidence of a native loader. Dynamic lookup adds a one-time lookup cost and maintenance of symbol/version validation. |
| D: small C ABI adapter | **Selected prototype**, because it hides C++ and CUDA internals and is independently testable. S still cannot call it. Per-call allocations and synchronous copies make this proof slow; stream, lifetime and threading semantics need explicit evolution, not hidden ownership. See [ABI](QWEN36_NATIVE_S_CUDA_ABI.md). |
| E: existing runtime facilities | Existing S intrinsic/syscall facilities and seed runtime exist; no verified native facility resolving an arbitrary C function and calling it with this signature was found. Extending the native backend/runtime or using another independently verified native ABI path is necessary for this direct approach. |

The smallest missing capability for A/B is native lowering of an external call with System V argument/result conventions and emitted external symbol relocation, followed by a linker/startup path that can resolve it. A dynamic-loader alternative also needs a native callable loader interface and a safe indirect-call ABI. These are not proved to be the only possible designs. No external compiler changes were made. C boundary overhead is expected to be negligible relative to kernels, but this prototype's allocations, transfers and synchronization dominate; no overhead benchmark has been run.

## Reproduction and current results

From the NeurX repository root:

```bash
test/native-s-cuda-bridge/run.sh
test/native-s-cuda-bridge/probe_native_s.sh
python3 scripts/run_cuda_sanitizer.py --tool memcheck -- artifact/build/native_s_cuda_bridge/bridge_test
python3 scripts/run_cuda_sanitizer.py --tool initcheck -- artifact/build/native_s_cuda_bridge/bridge_test
LD_LIBRARY_PATH="$PWD/artifact/build/cuda_sanitizer_bundle${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}" \
  compute-sanitizer --injection-path "$PWD/artifact/build/cuda_sanitizer_bundle" --target-processes all \
  --tool memcheck --leak-check full --error-exitcode 99 artifact/build/native_s_cuda_bridge/bridge_test
```

`run.sh` builds the shared library with `nvcc -std=c++17 -O2 -U_FORTIFY_SOURCE -D_FORTIFY_SOURCE=0 -Xcompiler -fPIC -shared`, links the C++ test with `g++ -std=c++17 -O2 ... -lneurx_cuda_bridge -Wl,-rpath,'$ORIGIN'`, and links `dlopen_test` with `-ldl`; exact commands and paths are in the script. Initial nvcc compile without the repository's fortify flags failed on `__builtin_dynamic_object_size`; retry with flags succeeded. First C test link failed as expected before the library existed. The native S probe intentionally exits 1 when the known external-call failure is reproduced; its control and external test each compile in an isolated directory because same-package files otherwise cause duplicate `main` declarations. Logs are under `artifact/build/native_s_cuda_bridge/`.

| Check | Current result |
|---|---|
| CUDA small 1/7 and large 262147 elements, three iterations | PASS; CPU comparison maximum absolute error 0 for the tested exactly representable values |
| Zero length and null pointer, negative and `INT64_MAX` length | PASS for specified cases; arbitrary non-null invalid pointers not safe or tested |
| Repeated init/shutdown and calls | PASS for test sequence; long-running and concurrent use not tested |
| No GPU (`CUDA_VISIBLE_DEVICES=-1`) | PASS: init returns unavailable |
| Native C `dlopen` + exported symbol + CUDA result | PASS; no implication of S dynamic loader support |
| CUDA memcheck and initcheck | PASS, zero errors in each test |
| CUDA memcheck `--leak-check full` | PASS, zero bytes in zero allocations reported for the test |
| Native S control | PASS: native S program builds and runs |
| Native S external bridge call | FAIL: external symbol rejected during code generation, before linking |

Acceptance gates: A **PARTIAL** (control builds; bridge test does not), B **FAIL**, C **PARTIAL** (real CUDA kernel called by C, not S), D **PARTIAL** (C retrieves correct result; S does not), E **PARTIAL** (C test only). Overall **PARTIAL**; no native S-to-CUDA execution and no Qwen migration is claimed. Context length, performance optimization, HTTP and full-model validation are outside this task.

Source created: `test/native-s-cuda-bridge/{bridge.h,bridge.cu,bridge_test.cpp,dlopen_test.cpp,native_control.s,native_call.s,external_labs.s,run.sh,probe_native_s.sh}`, this report and the ABI report. Existing inference implementation and S repository remain unchanged. Next engineering task: prove external-call lowering, relocations, startup/linking and scalar/pointer ABI in a native S compiler fixture; only then wire this adapter and verify S-driven vector results before considering Qwen lifecycle and session APIs.

## P0.2 follow-up (2026-12-04)

A new current-run investigation and six isolated external-call samples are in [external call investigation](QWEN36_NATIVE_EXTERNAL_CALL_INVESTIGATION.md). The current C-host bridge rerun passed; native S still fails before object generation. External `&float` parameters additionally fail MIR reference validation. C ELF relocation examples are real C outputs, not S proof. No native S-to-CUDA execution occurred and the S compiler repository was not modified.

## Authorized Phase A update

See [current Phase A work](QWEN36_NATIVE_EXTERNAL_CALL_INVESTIGATION.md#authorized-phase-a-work--current-run). An uncommitted integer-only native codegen candidate has limited isolated tests; full modified compiler build and native S source-to-object execution have not passed. No S-to-CUDA claim is made, and pointer, shared library and CUDA stages remain unstarted.
