# S Compiler Phase A.1 — Bootstrap recovery and integer external calls

## State and scope

Initial S: `main`, HEAD `7077376555947812469d84d8d28abdc989bea46a`; existing uncommitted `src/cmd/compile/internal/codegen/amd64_program.s` patch preserved. Initial NeurX: `main`, HEAD `fdf3846c0b471965f9472e6f43f14b2ae47dfe20`; prior report and bridge changes preserved. Neither repository was committed or switched. No NeurX inference production changes. Platform: Linux x86-64, Intel i5-12400F; installed S compiler `dev-707737655` and seed SHA-256 `5f3d61d2eeb76e4bffd4301037bad7d362aa71e59532ecb4c6f48650d5272b9a`. Existing native stage1 SHA-256 `75a0a83b61d38820eb6d3af4e0905372aadcc4ef6d5c585d666115a6a49212f6`; historical 180/600 s attempts timed out, without a complete runtime/peak-memory profile. No inference about their ultimate outcome.

## Root cause and safe workaround

`abi_analyze_types` in `src/cmd/compile/internal/abi/abiutils.s` contained `assign_param(state*, params[i], "", false)` and the equivalent results expression. Seed IR builds outer argument stack as `ARG inparams`, `ARG state mutable_borrow`, `ARG params`, `ARG i`, then nested `CALL __index_get`. The independent borrow-flow analysis in `standalone_borrow_flow.h:borrow_flow_transfer` rejects a nested CALL whenever an earlier pending outer argument is a mutable borrow (`for a < first: if reborrows[a] return false`). On both original and candidate AMD64 backends, the *whole function IR* was byte-identical and contains the same pending reborrow and nested index call; both 270-module compiler IRs failed at the same `CALL t229 __index_get` record. This confirms the same control-flow path and abstract pending-reborrow state, rather than inferring causation solely from matching error text.

Minimal reproducer `test/native-s-cuda-bridge/bootstrap-recovery/nested.s` fails native emission with `unproven native borrow control flow in process`, while `hoisted.s` reads the array element first and then calls with the local value; it emits a native ELF and returns 3 as expected. The safe source change hoists `params[i]` and `results[i]` before constructing the mutable `state` argument. The arrays are independent by-value function parameters, `state` is a local owner, and reading an element cannot mutate that owner; the rewritten order avoids holding a pending mutable borrow during indexing. No borrow checker or ownership rule was disabled or modified. This is a local source ordering change, not a general solution to nested mutable-borrow calls.

Existing `native_record_borrow_check.sh`, copied with only its root/output directory redirected to an isolated NeurX artifact directory, passed its nonescaping mutation, escape/alias/effect rejection, forged-IR rejection, and compiler-package ownership checks. Raw log: `artifact/build/native_s_cuda_bridge/bootstrap_recovery/borrow_regression.log`. This is representative safety coverage, not proof of all borrow semantics.

## Reproduction and results

From `/app/shuwen/neurx`:

```bash
test/native-s-cuda-bridge/bootstrap-recovery/run_recovery.sh
```

The script checks that the nested case is rejected and the reordered case executes, obtains the production source closure, builds native stage1 using `/app/shuwen/s/bin/s_seed --compile-native-unit` followed by `--emit-standalone-amd64`, checks the ELF with `/app/shuwen/s/misc/scripts/verify_true_selfhost.sh`, then runs two source-to-object Phase A suites with `S_COMPILER` set to the resulting native stage1. This uses seed to *build* stage1, but the tested S programs are compiled by the actual native ELF; seed hosted compatibility mode is not used as the inference test compiler. The generated S object is linked with a C test host that supplies the external functions and calls `s_native_entry`; a standalone S executable with shared library loader is not tested.

First build: source closure 270 modules, compile 79.63 s / peak RSS 748208 KiB, native emission 10.23 s / peak RSS 794100 KiB; native ELF hash `7016d6c364c687440acb278122eb5f48fe56c9d9aedc9e316376fb6445c23fa1`, true-selfhost artifact verifier exit 0. Second independent build via `run_recovery.sh`: compile 77.31 s / 747996 KiB, emission 9.92 s / 794076 KiB, exit 0; its ELF SHA-256 matched the first build (`7016d6c364c687440acb278122eb5f48fe56c9d9aedc9e316376fb6445c23fa1`), and precise tool hashes are recorded in `artifact/build/native_s_cuda_bridge/bootstrap_recovery/reproduce/`. Timings and peak RSS are `/usr/bin/time` process metrics, not a complete CPU-utilization profile. No fresh full stage2/3 convergence was attempted; earlier alternate native stage1 attempts at 180 and 600 seconds timed out, so full compiler self-host convergence remains NOT TESTED in this run.

Native stage1 tests exit 0:

- Existing isolated backend regression: `test/native-s-cuda-bridge/external-call/phase_a/run_isolated.sh`: generated external call, negative C `int` result, seventh stack argument, invalid symbols/conventions/types, C-host-linked fragment. Not by itself a full compiler test.
- `test/native-s-cuda-bridge/external-call/phase_a/run.sh`: actual S source → native ELF object → C object linkage → execution; zero/one/seven integer arguments, negative C int return, unused declaration, and `readelf` undefined symbols + `R_X86_64_PLT32` for live calls.
- `test/native-s-cuda-bridge/bootstrap-recovery/phase_a_extended/run.sh`: actual S source → object → linked execution, INT_MIN/INT_MAX returns, six/eight integer arguments, internal S call, and fail-closed unsupported float argument and invalid external symbol. A 64-bit external return syntax probe was rejected by the current frontend; general int64 C ABI support remains unverified.

All commands, logs, artifacts and exit statuses are under `artifact/build/native_s_cuda_bridge/bootstrap_recovery/`. Reproduction script records the exact source list and includes explicit 60/300 s timeouts; first and second runs completed within them.

## Status and limitations

| Item | Status |
|---|---|
| Minimal pending-borrow reproducer and source-order workaround | PASS for tested forms |
| Reproducible current-source native stage1 ELF | PASS twice; full stage2/3/4 convergence NOT TESTED |
| Phase A S→native object→C integer call and ELF relocation | PASS for listed cases |
| Borrow safety | PARTIAL: existing targeted negative tests passed; not a comprehensive proof |
| External pointer ABI, shared-library linking, S→CUDA | NOT TESTED / out of scope |

The prior AMD64 candidate remains uncommitted in `src/cmd/compile/internal/codegen/amd64_program.s`; `src/cmd/compile/internal/abi/abiutils.s` is also modified. Added NeurX test and reporting files are under `test/native-s-cuda-bridge/bootstrap-recovery/` and this report. No GPU inference or Phase B work was performed. The C ABI implementation covers the tested 32-bit C `int` subset; arbitrary integer widths, variadic arguments, aggregates and floating/pointer ABI remain unsupported or unverified. Do not use this result to claim native S-to-CUDA completion.
