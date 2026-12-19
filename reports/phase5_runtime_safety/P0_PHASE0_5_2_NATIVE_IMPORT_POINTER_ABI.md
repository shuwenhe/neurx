# P0 Phase 0.5.2 — native imports and typed pointer ABI

## Result and baseline

**Phase acceptance: FAIL / PENDING.** Native signed C `int` imports work in an isolated compiler rebuilt from current S source. Typed pointers and 64-bit native returns are not supported by the verified path. No production inference or CUDA source was modified and no GPU workload was started.

S `main` HEAD `55968e055c6d9470891bd85857b5b79efac54bfd`; pre-existing untracked `test/neurx-ledger-abi/` preserved. NeurX `main` HEAD `cc3f871be29d976aa6105eb41419c9e2df1557f0`; previous P0 reports preserved. `nvidia-smi` at 2026-12-19 09:52 Asia/Shanghai showed 502 MiB in use by five GUI processes including one C+G process. Installed compiler `bin/s_compiler` SHA-256 `ddba78e8b1e03271d7f6f288c53d55df06d7f6b91c58eb5418a3d8ea1d5b2583`; isolated rebuilt compiler `/tmp/neurx_p052_s/bin/s_compiler` SHA-256 `64281ac45e30813fa3a3f54e7bd92311c96e31eee2960794b810fba481dd9b37`. The installed compiler was not replaced.

## Import diagnosis and reproduction

`bash test/native-external-abi/run_libc_labs.sh` with the installed driver exits 1: `unresolved external function: main.foreign_labs`. The fixture uses `extern "libc:labs" func foreign_labs(int value) int`. The same command with `S_COMPILER=/tmp/neurx_p052_s/bin/s` exits 0 and prints `PASS libc labs external symbol, argument and result` for small integer values. Thus the failure is specific to the installed compiler artifact versus the rebuilt current source; the precise origin inside the installed binary was not established. Do not infer general pointer or C-long correctness from this success.

The checked-in parser stores the external library annotation (`src/cmd/compile/internal/parser/syntax/canonical_parser.s`), `src/cmd/compile/internal/ir/program_lower.s:program_signature_with_enums` splits `libc:labs` into library and native symbol, and `src/cmd/compile/internal/codegen/amd64_program.s:amd64_emit_call_with_values` emits `call <symbol>@PLT`. `amd64_external_error` limits this path to `c`/`libc` and `int` parameters and results. The same emitter unconditionally applies `movslq %eax, %rax` to external non-void returns: this is an explicit signed 32-bit result policy, not a safe C `long` or pointer-return ABI. Linker behavior and executable tests below establish this only for the tested AMD64 paths.

The isolated compiler was built without replacing installed artifacts:

```sh
mkdir -p /tmp/neurx_p052_s
cp -a src test misc bin makefile /tmp/neurx_p052_s/
make -C /tmp/neurx_p052_s compiler > /tmp/neurx_p052_compiler_build.log 2>&1
S_COMPILER=/tmp/neurx_p052_s/bin/s bash test/native-external-abi/run_libc_labs.sh
```

Build and test exited 0. Exact build and runtime toolchain and system libraries still matter; no complete self-host bootstrap was performed.

## Object, relocation, and execution evidence

`/tmp/neurx_p052_s/bin/s --emit-native-object test/native-external-abi/libc_c_int_test.s /tmp/neurx_p052_libc.o` exited 0. `readelf -Ws /tmp/neurx_p052_libc.o` lists undefined global `abs`, `close`, `dup2`, and exported `s_native_entry`; `readelf -r` lists seven `R_X86_64_PLT32` relocations to those libc symbols. Object SHA-256 `93572675044282c14a2c691bea40c4abd073c90d3903b97d806cf469f4e0b9dc`.

Copying that existing S fixture to an otherwise empty `/tmp/neurx_p052_cint/main.s`, running `/tmp/neurx_p052_s/bin/s build /tmp/neurx_p052_cint/main.s -o /tmp/neurx_p052_cint/program` and executing the result both exit 0. It tests multiple `abs` inputs, `close(-1) == -1` and `dup2(-1,-1) == -1`, including argument passing and signed C-int error results. Binary SHA-256 `ae5568e4f3e6cf275b44fe73f41294dd7a2b66e61fdd7a93edb9531aa775dbe0`. It does not prove errno, pointer returns, full ABI coverage, or every error case.

A minimal `extern "libc:neurx_p052_symbol_not_present" func missing() int` program emitted an object, but linking it with the existing `test/native-codegen/runner.c` via `gcc` exited 1 with `undefined reference to neurx_p052_symbol_not_present`. This verifies the tested absent-symbol link failure.

The existing `test/native-external-abi/libc_integer_regression_test.s`, copied into a separate empty package directory and built with the isolated compiler, builds but exits 7: the existing fixture identifies its large `labs` result comparison as case 7. This agrees with the inspected 32-bit sign-extension implementation. Neither arbitrary 64-bit return values nor pointer-sized native returns are established.

## Typed pointer probe and proposed design

A minimal program declaring `extern "libc:free" func release(int* value)` and `func main(int* value) int { release(value); return 0 }` fails `--emit-native-object` before emission with `unproven reference parameter: main.release.value (&mutint)`. No actual pointer identity, native pointer argument/return, null pointer, or invalid-pointer test executed. Failure is in the ownership/reference validation stage before a usable object, and the AMD64 external type gate independently permits only `int`. Passing an S integer is not evidence of a typed pointer ABI.

A design to investigate is a distinct opaque native pointer/handle type with an explicitly specified nullable representation, ownership and lifetime rules, plus explicit C-width scalar types. Carry the declared ABI type and external symbol through semantic validation, MIR, SSA, and target lowering; select return extension from that ABI type and reject unsupported or unproven conversions. Test actual native pointer argument, pointer return, null and identity with existing native functions, and inspect relocations and generated instructions. This is a proposed direction, not an implemented or validated design; do not dereference arbitrary values or equate pointer transport with memory safety.

## Native-build regression

Before changes `bash test/native-build/check.sh` exited 1 at `unsupported source accepted`. Its fixture was `func main() int { if true { return 1 }; return 2 }`, a valid boolean conditional rather than invalid S. The test expected an old implementation limitation. The regression script now compiles and executes that valid conditional, and separately verifies that `if 1` is rejected with `if condition must be bool`, preserving validation. No parser/type-checker validation was weakened.

After that correction the same script exits 1 later: `production build called a function hidden by an integer parameter`. Minimal source:

```s
package main
func helper(int value) int { return value + 1 }
func main(int helper) int { return helper(2) }
```

Both installed and rebuilt compilers accepted it. In canonical semantic checking, the `expr.name(callee_name)` branch in `src/cmd/compile/internal/semantic/semantic.s` resolves a function through `resolve_call_callee_in_scope` without first rejecting a shadowing local value; the old `native_frontend.s` has a separate `integer binding is not callable` guard. The precise policy for all callable values and qualified names needs tests before changing canonical resolution, so this separate validation defect remains open. Both failures predate the test-only correction; no native ABI code was changed.

## Regression and bootstrap

- `bash test/native-bootstrap/verify.sh`: exit 0, existing stage1 generated and executed its existing fixture, expected exit 156. This is not a fresh complete bootstrap.
- `bash test/native-build/check.sh`: FAIL as described; after fixture correction it reaches the shadowed-call failure.
- Signed C-int fixture: PASS for described cases with isolated rebuilt compiler.
- Large native return fixture: FAIL (exit 7).
- Full compiler regression suite, fresh complete bootstrap, typed-pointer and null tests: NOT RUN / BLOCKED by current support.

## CUDA assessment

Selected S-to-S signed 64-bit values were previously tested, but device pointers, `cudaStream_t`, and `cudaEvent_t` are not verified as native typed arguments or returns. CUDA error codes require separately verified C-int signatures and calls. Allocation, owner, and session IDs may be represented using an appropriately defined integer domain, but uniqueness and ownership enforcement are not provided here. Handle representation, calling CUDA, asynchronous dependency tracking, and release authorization are four distinct capabilities; none is established by these libc tests.

## Changed files and acceptance

- S `test/native-build/check.sh`: corrected stale conditional expectation and added a real invalid-condition check. No S compiler implementation source changed.
- NeurX: this report. Existing Phase 0.5.1 S prototype and prior reports retained.

| Criterion | Status | Evidence |
| --- | --- | --- |
| Native import, link, C-int execution | PASS, scoped | Rebuilt compiler, libc tests and PLT relocations. |
| Native pointer args, returns, identity, null | PENDING | Typed pointer rejected before object emission. |
| 64-bit native return | FAIL | Existing large `labs` fixture exits 7; emitter sign-extends 32 bits. |
| C-int success and error codes | PASS, scoped | `abs`, `close(-1)`, `dup2(-1,-1)` fixture. |
| Missing symbol rejection | PASS | Link fails with undefined reference. |
| Compiler validation and regressions | FAIL | Shadowed integer call accepted. |
| Existing bootstrap | PASS, scoped | Existing stage1 verification only; fresh full bootstrap PENDING. |
| CUDA invocation and lifecycle | PENDING | Not attempted. |
