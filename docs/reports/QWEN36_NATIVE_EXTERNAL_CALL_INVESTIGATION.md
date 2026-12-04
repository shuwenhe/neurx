# Native S external calls investigation — 2026-12-04

## Scope and state

NeurX initial branch `main`, HEAD `fdf3846c0b471965f9472e6f43f14b2ae47dfe20`, existing Phase 4 report changes and untracked bridge files preserved. S initial branch `main`, HEAD `7077376555947812469d84d8d28abdc989bea46a`, clean status and diff. No S files modified, no branches changed or commits. Host x86-64 Linux, S compiler `dev-707737655`, NVIDIA RTX 4060 Ti, driver 580.159.03, nvcc 12.0.140. See [bridge](QWEN36_NATIVE_S_CUDA_BRIDGE.md) and [ABI](QWEN36_NATIVE_S_CUDA_ABI.md).

From NeurX root `test/native-s-cuda-bridge/run.sh` exited 0 (`PASS max_abs_error=0`, unavailable and dlopen PASS). `test/native-s-cuda-bridge/probe_native_s.sh` exited 1: control ELF compiled and ran; `s --emit-native-object main.s native_call.o` printed `unresolved external function: main.neurx_cuda_init`. Raw outputs: `artifact/build/native_s_cuda_bridge/p02_run.log`, `p02_probe.log`, `native_call.log`. No native S-to-CUDA call occurred.

## Failure boundary and pipeline

- Source `extern "libc:bridge_test" func bridge_test(int value) int` reaches native codegen for integer tests; parser and semantic analysis are not the immediate failure in these cases. Even an unused declaration is rejected.
- Parser `/app/shuwen/s/src/cmd/compile/internal/parser/syntax/canonical_parser.s` records `extern_library` in `function_decl`; `/semantic/semantic.s` preserves it and `is_external` in the function binding. `ir/program_lower.s:program_signature_with_enums` splits library and external symbol and stores `calling_convention`; `mir/program.s` stores these fields. `ssa/function_lower.s:function_ssa_append_function` and `function_ssa_append_call` copy them; `ssa/program.s` validates call metadata. These are source findings, not a complete observed source-to-SSA dump.
- Ran S repository's isolated `test/native-external-abi/run_signature_metadata.sh` and `run_metadata_lowering.sh` with `TMPDIR` inside the NeurX artifact directory: both exit 0 and test extracted production conversion routines. These tests use fixtures/substitutes and **do not establish full parser-to-SSA preservation** for our actual sources. There is no demonstrated public SSA dump in this run.
- `--emit-mir main.s output.mir` on the six samples returned `mir-error compiler:4: expected 'main', found ''`; its path is a different MIR diagnostic frontend and does not prove the structured native MIR was absent. The native object route reports `native-codegen=structured-mir-to-ssa-to-amd64` for the working control. The external rejection happens inside `codegen/amd64_program.s:emit_function_ssa_amd64`, after SSA verification and before assembly is returned. `mir/program.s:mir_program_function_error_with_globals` separately rejects external `&float` parameters as `unproven reference parameter`. Multi-reference test fails semantic return-type checking; its exact cause is not yet established.
- `core/native_build.s` writes emitted assembly, invokes GNU `as --64`, then for executables `ld -m elf_x86_64 -nostdlib`. On an external case it reaches neither assembler nor linker. The S native generator uses `amd64_function_name(target)` for internal calls, not external symbol names; it needs an explicit external case. A `-l` option alone cannot fix codegen or startup.

## Reproducible ladder

`test/native-s-cuda-bridge/external-call/run.sh` isolates each sample and executes `s --emit-mir main.s output.mir`, `s --emit-native-object main.s output.o`, and C reference `cc -O0 -fPIC -c`, `readelf -h`, `readelf -Ws`, `readelf -r`, `objdump -dr`. All logs and C artifacts are under `artifact/build/native_s_cuda_bridge/external_call/`. The native-object failure is an executed failure, not proof of successful runtime or linker behavior.

| Case | Parser / semantic (observed via native path) | MIR / SSA evidence | Native object | Link / runtime |
|---|---|---|---|---|
| A declaration only | Passed far enough to reach codegen | CLI MIR export fails; isolated metadata routines pass, full path not dumped | FAIL: external rejected even unused | BLOCKED |
| B zero args | Passed far enough to reach codegen | Same limitation | FAIL: external rejected | BLOCKED |
| C integer | Passed far enough to reach codegen | Same limitation | FAIL: external rejected | BLOCKED |
| D `&float` | Parsed and passed semantic stage | MIR validation FAIL `unproven reference parameter` | FAIL before backend external check | BLOCKED |
| E 3 references + int64 | Parsed; FAIL `e3008 return type mismatch` | NOT RUN on native path | FAIL before object | BLOCKED |
| F separate C unit | S same as C; standalone `external.c` C object compiled | S same as C | S FAIL; C object PASS | S + C link/runtime BLOCKED |

Original `float*` tests also produced semantic errors; S reference syntax `&float` was tested independently and is **not proven** to be ABI-compatible with C `float*`. S `float` representation and borrowed reference layout must be established separately before passing `float*` or arrays. The compiled CUDA adapter's valid host-pointer contract remains unchanged.

## AMD64 and ELF reference

A separately generated C `reference.o` contains undefined global `bridge_test_zero`, `bridge_test`, `bridge_test_pointer`, `bridge_test_add`; `.rela.text` holds `R_X86_64_PLT32` calls with addend -4. `readelf`/`objdump` output is in `c-symbols.txt`, `c-relocations.txt`, `c-disassembly.txt`. This proves the C toolchain output only, not S object relocation. Native S internal-call assembly generated from `internal.s` passes one integer in `%rdi` and returns in `%rax`; C reference uses `%rdi`, `%rsi`, `%rdx`, `%rcx` for the pointer/pointer/pointer/int64 call and `%eax` for C int return. C float reference uses `%xmm0/%xmm1`; no S external floating-point ABI is verified.

System V AMD64 scalar integer/pointer arguments use `%rdi`, `%rsi`, `%rdx`, `%rcx`, `%r8`, `%r9`, subsequent arguments stack; scalar float arguments use SSE registers, scalar integer result `%rax` (C int `%eax`) and scalar float result `%xmm0`. Stack must be 16-byte aligned immediately before call. `%rbx`, `%rbp`, `%r12`–`%r15` are callee-saved; other ordinary integer argument registers and XMM registers are caller-saved. Variadic calls have additional `%al` and promotions rules; exclude variadics, by-value structs and callbacks from first implementation. Structs require ABI classification, alignment and padding checks; do not infer representation from internal S records.

## Proposed minimal patch (not implemented)

1. In `internal/mir/program.s`, retain fail-closed reference policy until an explicitly scoped external pointer representation and borrow/lifetime rules exist; design and test that separately. First target zero-argument and integer-only external calls, rejecting unsupported signatures.
2. In `internal/codegen/amd64_program.s`, distinguish external declarations from internal functions, validate symbol names and supported `c` signature, emit no body for external declarations, and generate assembler `call <external-symbol>@PLT` for supported external calls. Ensure C int width/sign extension, arguments, return value, stack alignment and callee-saved behavior are tested; do not merely remove the current guard.
3. Use GNU `as` to emit undefined global symbol and `R_X86_64_PLT32`; verify `readelf -Ws/-r` and `objdump -dr`. Ensure malformed/unrecognized library names, unsafe assembler symbol strings, unsupported float/aggregate/variadic signatures fail clearly.
4. In `internal/core/native_build.s` and driver interface, add a narrowly defined explicit external-object/shared-library linking interface and dynamic-loader/startup policy, preserving existing no-library default behavior. Test executable `DT_NEEDED`, runtime search, unresolved symbol failure and explicit linker inputs; avoid interpolated shell commands.
5. Add tests at parser→MIR→SSA integration, native integer calls, 0/1/6/7 arguments, sign/width boundaries, stack and register preservation, unused declarations, ABI-rejection and ELF relocation, separate-unit and shared-library calls. Then design pointer handles/ownership and test pointer and vector output; only after all that run S-controlled CUDA and sanitizer.

This affects external call compilation, ABI and linking behavior; default programs must remain compatible and regressions require full compiler tests. Supporting CUDA pointer buffers, C float versus S float, exceptions, callbacks, concurrency and multi-platform ABI remain separate validation items. Changes to `/app/shuwen/s` require explicit user authorization. No compiler patch or native S CUDA test was made in this investigation.

## Authorized Phase A work — current run

Starting S branch `main`, HEAD `7077376555947812469d84d8d28abdc989bea46a`, initial status and diff clean; NeurX branch `main`, HEAD `fdf3846c0b471965f9472e6f43f14b2ae47dfe20`, prior report and bridge changes retained. User authorized S repository edits. No commit or branch switch.

**Phase A: PARTIAL; full compiler validation blocked.** S `src/cmd/compile/internal/codegen/amd64_program.s` has an uncommitted candidate: skip emitting bodies for external declarations; validate C calling convention, identifier characters and an integer-only signature; emit `call external_symbol@PLT`; sign-extend 32-bit C integer results. Pointer, float, aggregate and variadic support are not claimed. This is not a finished or reviewed ABI: integer-width, boundaries, register preservation, unused declaration, unsupported input, link/startup and source-to-object coverage remain necessary.

Test-first `test/native-s-cuda-bridge/external-call/phase_a/run.sh` failed against installed compiler with `unresolved external function: main.foreign_zero` (log `artifact/build/native_s_cuda_bridge/phase_a_red.log`). A separate native-S-compiled isolated harness extracts actual changed generator functions, validates invalid symbol/convention/type rejection, produces a C-call assembly fragment, and invokes GNU assembler and a C harness: `test/native-s-cuda-bridge/external-call/phase_a/run_isolated.sh` exits 0. The output shows undefined `bridge_negative`, `R_X86_64_PLT32` and successful negative integer return; a separate generated seven-argument snippet returned 28. This probes real backend functions with manually constructed SSA and wrapping assembly, **not a native S source-to-object compiler test or a native S CUDA call**.

A source-closure build of the modified compiler with `s_seed --compile-native-unit` succeeded, but `s_seed --emit-standalone-amd64` failed `unproven native borrow control flow in abi_analyze_types at IR record 3326 (CALL t229)`; identical command with the HEAD version of the only modified S file reproduced the identical failure. Logs are `artifact/build/native_s_cuda_bridge/p02_phase_a_compiler/{build.log,baseline_build.log}`. An isolated seed-hosted full SSA probe also failed at `unknown arg value: value.field_names`; using the installed native compiler to build a reduced generator hit a prelude generic return-type error. None proves the candidate compiler works. The alternate previously-built native stage1 was evaluated with explicit timeouts; results and logs are described below.

Phase B pointer ABI, Phase C shared-library linking, Phase D S→CUDA and GPU sanitizer: **NOT RUN** in this phase. The existing C-host CUDA results remain historical to this run. Per the required sequential gates, do not proceed to B until the full Phase A compiler test and regression checks pass. Do not infer user authorization to disable the pre-existing borrow checks; their failure may require a separate, broader compiler repair.

The alternate `/app/shuwen/s/.bootstrap/native-imports/stage1 --compile-unit` attempt on the complete 270-module source closure produced no output and timed out with exit 124 at both 180 seconds and 600 seconds (`stage2_attempt.log`, `stage2_long.log`). A timeout does not establish the cause or prove the compiler would never finish. The seed baseline error points at IR record `CALL t229 __index_get` within `abi_analyze_types`; proving or fixing that control-flow analysis remains separate work. Final checks: isolated generator test passed again, and `git diff --check` passed in both repositories. S remains on `main`, with only `src/cmd/compile/internal/codegen/amd64_program.s` modified; no commits.

## Phase A.1 recovery

A source-order workaround restored reproducible native stage1 builds without modifying the borrow checker. Native stage1 compiled and ran the tested S-to-C integer calls, including ELF relocations and six/seven/eight arguments. See [Phase A.1 evidence](S_COMPILER_PHASE_A1_BOOTSTRAP_RECOVERY.md) for exact tests and limits; full stage2/3 convergence, pointer ABI, shared-library linking and S-to-CUDA remain unverified.

## Phase A.2 acceptance in progress

A fresh stage1 reproduced SHA-256 `7016d6c364c687440acb278122eb5f48fe56c9d9aedc9e316376fb6445c23fa1` and passed native S source-to-object integer tests including signed `INT_MIN`/`INT_MAX` register and stack arguments. Stage2 and subsequent stages require their own completed evidence. Eight original regression scripts fail after expanding MIR coverage, so Phase A remains **PARTIAL**, and the test subset is not a full regression acceptance. See `/app/shuwen/s/docs/reports/NATIVE_EXTERNAL_CALL_PHASE_A_ACCEPTANCE.md` and `test/native-s-cuda-bridge/bootstrap-recovery/phase_a_acceptance.json` for status and logs. This is not native S-to-CUDA execution.

## Phase A.2.1 — stage2 and regression diagnostics

The newly built stage2 completed in 2067.37 s and passed native ELF, official source-dependent execution, and the tested integer S-to-C object/link/run checks. The eight original failures are seed-hosted scripts, not eight stage2 compiler failures: seven omit the prelude source; the eighth omits the declaration giving an index-producing function its `int` return type. Isolated fixture copies show the seed-hosted field-resolution errors disappear when omitted fields are explicitly initialized; later SSA and frontend typing errors remain unresolved. Stage3 subsequently completed, passed native execution and tested integer calls, and matched stage2 byte-for-byte; the previously queued stage4 is running. Phase A remains **PARTIAL**; see [A.2.1 diagnostics](S_COMPILER_PHASE_A2_1_DIAGNOSTICS.md) and the machine-readable acceptance record. No CUDA inference claim follows.

## Phase A.2.2 convergence

Stage4 completed and passed native artifact and source-dependent execution checks. Stage2, stage3 and stage4 executables and assembly files compare byte-for-byte. Native S integer external-call object/link/run tests, including argument counts 0–8, passed. The corrected frontend, MIR and AMD64 backend regressions passed; one seed-hosted SSA regression still fails on a duplicate value ID while the same SSA preservation and full fixture pass as a native executable. Phase A remains **PARTIAL**; see [A.2.2 evidence](S_COMPILER_PHASE_A2_2_CONVERGENCE.md).
