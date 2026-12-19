# P0 Phase 0.5.1 — S native ABI investigation

## Status and baseline

**PENDING.** NeurX `main` HEAD `cc3f871be29d976aa6105eb41419c9e2df1557f0`; the pre-existing untracked P0 Phase 1 report was preserved. S `main` HEAD `55968e055c6d9470891bd85857b5b79efac54bfd`, initially clean; `bin/s_compiler` SHA-256 `ddba78e8b1e03271d7f6f288c53d55df06d7f6b91c58eb5418a3d8ea1d5b2583`. Production code and compiler source were not changed. At 2026-12-19 09:47 Asia/Shanghai `nvidia-smi` showed 502 MiB occupied and five graphical processes, one C+G. No CUDA workload was launched.

## Parser diagnosis

`src/device/cuda_runtime_binding.s:3` is `extern func cudaGetDeviceCount(int* count) -> int`. The canonical parser accepts the `int* count` parameter syntax, then expects a return type immediately after `)`. It invokes `canonical_parse_type`, which invokes `canonical_path`; the token `->` is not an identifier. `canonical_path` emits `expected identifier` (`src/cmd/compile/internal/parser/syntax/canonical_parser.s`, functions `canonical_function`, `canonical_parse_type`, `canonical_path`). The arrow is unsupported syntax here; this evidence does not establish a parser defect. The original source also uses multiple returns, pointer casts and other constructs, which have not been individually validated.

Minimal reproduction, using the same installed driver:

```s
package main
extern func sample(int* count) -> int
func main() int { return 0 }
```

`bin/s --emit-native-object /tmp/neurx_abi_arrow.s /tmp/neurx_abi_arrow.o` exits 1: `canonical parser:2: expected identifier`. Replacing `-> int` with `int` gets beyond parsing but exits 1: `unproven reference parameter: main.sample.count (&mutint)`. This is not a working CUDA binding and removing the arrow alone is not an ABI fix.

## Small S prototype

S repository files `test/neurx-ledger-abi/lifecycle_transition.s` and `test/neurx-ledger-abi/lifecycle_test.s` implement and test a pure integer transition function. State values 0–6 represent ALLOCATED, ACTIVE, COMPLETION_PENDING, RELEASE_AUTHORIZED, RELEASED, QUARANTINED, and RECOVERY_PENDING. Operations 0–6 advance, pend, authorize, release, quarantine, begin recovery, and recover/release respectively. A negative result rejects the transition. Ownership and session inputs are caller-supplied match flags, and outstanding is a caller-supplied count. **There is no allocation registry, identity validation, event query, concurrency control, actual release, or CUDA integration.** This is a transition prototype, not a lifecycle ledger.

Test-first: compiling `test/neurx-ledger-abi/lifecycle_test.s` before adding the function exited 1 with `undefined function [anchor=ledger_transition]`. Then:

```sh
mkdir -p /tmp/neurx_ledger_p051
cat test/neurx-ledger-abi/lifecycle_test.s test/neurx-ledger-abi/lifecycle_transition.s > /tmp/neurx_ledger_p051/main.s
bin/s build /tmp/neurx_ledger_p051/main.s -o /tmp/neurx_ledger_p051/test
/tmp/neurx_ledger_p051/test
```

Exit 0. Cases cover the ordinary path, supplied owner/session mismatches, outstanding dependency rejection, repeated release, invalid transition, and quarantine/recovery. They do not verify the truth of the supplied flags or counts. Binary SHA-256 `064b9b7f91ac52eebe845ff11273e2b4ea020d404a8df5db7e9836e89bd55b47`.

## Symbol, integer and import evidence

For source `package main\nfunc main(int value) int { return value }`, `bin/s --emit-native-object /tmp/neurx_abi_identity.s /tmp/neurx_abi_identity.o` exited 0. `nm -g` shows global `s_native_entry` and `s_native_fn_0`. Linking the existing `test/native-codegen/runner.c` with `gcc -O0 test/native-codegen/runner.c /tmp/neurx_abi_identity.o -o /tmp/neurx_abi_identity_runner` succeeded. The runner printed exactly `1099511627776`, `-9223372036854775808`, `9223372036854775807`, and `-1` for those respective arguments, each exit 0. This demonstrates selected signed 64-bit integer bit patterns and an integer -1 through this entry/return path. It does not test native pointer types, dereference, ownership, pointer-return ABI, or native error propagation. Object SHA-256 `b9a14ee0c7be6157c4c16dab7e383fffd820705ec86c9ed133d5a8e2a1a58d95`; runner `4369c6e839748e7fd863cbf9ed94d020b0816296944f1b94634da48bd47127fd`.

`bash test/native-external-abi/run_libc_labs.sh` exited 1: `unresolved external function: main.foreign_labs`. The existing fixture uses `extern "libc:labs"`; this is a specific failed native-import test, not proof that every possible import path is unsupported. A safe next step is an S compiler change that preserves external symbol/type metadata through lowering and emits correctly typed ABI calls, preceded by failing isolated import, integer-width, pointer and ownership tests; the failure has not yet been localized enough to assert which compiler pass requires changes.

## Compiler regressions

- `bash test/native-bootstrap/verify.sh`: exit 0; existing stage1 generated and executed the existing bootstrap fixture, returning expected 156. This is a limited existing-stage verification, not a fresh complete bootstrap.
- `bash test/native-bootstrap-diagnostic/canonical_declaration_ast_check.sh`: exit 0; existing canonical declaration check passed.
- `bash test/native-build/check.sh`: exit 1, `unsupported source accepted`; its prior native build/object steps ran before this failure. This is an existing test failure, not a passing suite.
- `bash test/native-external-abi/run_libc_labs.sh`: exit 1, unresolved external function as above.
- `bash test/native-codegen/check.sh`: exit 0; existing SSA/AMD64 codegen, ABI harness, and standalone startup checks passed.
- Full compiler suite and fresh bootstrap: NOT RUN.

## CUDA compatibility and acceptance

A signed S integer can carry tested 64-bit patterns, but that alone does not establish safe representation of arbitrary pointer or opaque-handle values, correct C ABI widths, pointer lifetime, or round-trip pointer identity. CUDA device pointers, `cudaStream_t`, and `cudaEvent_t` remain unverified as native handles. Allocation/session/owner IDs can conceptually use tested integer values, but uniqueness and storage are not implemented. Error-code return width and signedness from CUDA are unverified. Calling CUDA and safely tracking asynchronous completion are separate, untested capabilities.

| Criterion | Status | Evidence |
| --- | --- | --- |
| Original syntax issue precisely identified | PASS | Arrow reproduction and parser trace; subsequent pointer lowering fails. |
| Native object export | PASS | `nm` and executable existing runner. |
| Selected signed 64-bit round trips | PASS | Four executable identity inputs, not exhaustive ABI validation. |
| Native import and error propagation | FAIL | Existing libc import test unresolved; native error propagation unverified. |
| Actual pointer argument and return | PENDING | No typed pointer interoperability test. |
| S ownership/session lifecycle ledger | PENDING | Stateless transition prototype only. |
| Compiler regressions and full bootstrap | FAIL / PENDING | Native build test failed; full suite and fresh bootstrap not run. |
| CUDA handles, calls, asynchronous safety | PENDING | No CUDA integration or execution. |
