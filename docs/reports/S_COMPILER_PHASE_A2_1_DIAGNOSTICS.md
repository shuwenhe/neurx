# S compiler Phase A.2.1 diagnostics

Status: **PARTIAL**. The newly generated stage2 is valid and its integer external-call tests pass. The original full-regression failures remain; isolated copies identify omitted fixture fields behind the first seed-hosted field-resolution failures, while subsequent SSA and frontend errors remain unresolved. Stage3 has completed; stage4 is still running. No pointer ABI, CUDA, PQC, or production inference work was performed.

## Repository state and provenance

At the beginning of this investigation S was on `main`, HEAD `7077376555947812469d84d8d28abdc989bea46a`, with existing uncommitted changes in `src/cmd/compile/internal/abi/abiutils.s` and `src/cmd/compile/internal/codegen/amd64_program.s`; NeurX was on `main`, HEAD `6f2a61c2fb8833ac20d3b657a09aba04cd4cbae8`, with pre-existing report and test changes. The earlier A.2 report recorded NeurX HEAD `fdf3846c0b471965f9472e6f43f14b2ae47dfe20`; that difference was already present when this investigation began. No branches were changed and no commit was created.

## Stage2 and stage3

The previous native stage1 process, PID 338730, completed before this investigation began. The recorded build used stage1 `--compile-unit` on the 270-source closure, with `S_SOURCE_ROOT=/app/shuwen/s`, `S_BOOTSTRAP_PROGRESS=1`, and a 7200 s timeout; exact source list and stage command are in `artifact/build/native_s_cuda_bridge/phase_a2_20261204_pcozd5/{sources,stage2_command.txt}`. Compile exit 0, elapsed 2067.37 s, CPU 99%, peak RSS 2965016 KiB. Emit via stage1 `--emit-bin stage2.sasm stage2` exit 0, 0.97 s, peak RSS 70776 KiB. The final PID/PPID and memory after process exit are not available; a prior observation at 24m26s showed PID 338730, 99.9% CPU and RSS 2873576 KiB. Its log advanced from MIR lowering/verification to `CODEGEN` and `WRITE`, then completed.

Stage2 SHA-256 `01c7a82b0fb98d789adccd2e3340be8be8e3f7cebb245b067184540b44c79049`; it is an executable ELF64 x86-64 SYSV, statically linked, with no dynamic section. The project `verify_true_selfhost.sh` passed and `src/cmd/dist/checks/selfhost-execution.sh` generated and executed two distinct source-dependent native programs successfully. `stage2 --version` returns usage rather than a version identity; the working compiler identity is supported by its native artifact verification and source-dependent execution, not by a version string.

Stage2's native S source-to-object tests for zero/eight-argument and signed-boundary calls, ELF undefined symbols and PLT relocations, C-host linking, execution, stack alignment, and callee-saved registers passed. Results: `artifact/build/native_s_cuda_bridge/phase_a2_accept_TVFSC3/summary.json`. These are S-generated objects executed under a C test host, not S-to-CUDA tests.

The previous turn had already queued stage3 and stage4. The continuation launched stage3 when stage2's compile, emit and true-selfhost verification passed; the separate basic execution check ran concurrently, so stage3 was launched **before that execution check finished**, not after it. Stage3 subsequently completed: compilation exit 0, 906.97 s, 99% CPU, 2138656 KiB peak RSS; emit exit 0, 0.79 s; true-selfhost and official source-dependent execution checks passed. Its binary SHA-256 is `01c7a82b0fb98d789adccd2e3340be8be8e3f7cebb245b067184540b44c79049`, byte-identical to stage2; their `.sasm` files also compare byte-for-byte and both hash to `2766a2ee0285dbfea11ac02ec24eb2c50cc4467eb3add9909f4878eb4cf70781`. Stage3 native integer external-call checks passed; the regression command returned 1 on the same eight seed-hosted suites (`artifact/build/native_s_cuda_bridge/phase_a2_accept_p8N0Of/summary.json`). The previously queued stage4 is running, PID 418678, PPID 418677, so stage3 self-compilation and stage4 convergence are not yet established.

## Eight original failures

The acceptance script passes its `S_COMPILER` into native-object tests and selected native suites, but the eight failing scripts invoke `/app/shuwen/s/bin/s_seed` directly. Consequently the same failures appearing in a run labelled stage2 are **seed-hosted test failures**, not proof of failures in the new stage2 binary.

| Original case | Actual observed failure | Evidence-based classification |
| --- | --- | --- |
| `mir_validation` | `mir/program.s:1061:15: use of undeclared symbol 'std'` | Test source closure omits `src/prelude/prelude.s` |
| `ssa_lower_validation` | same | Same missing prelude source |
| `mir_aggregate` | same | Same missing prelude source |
| `mir_bitwise` | same | Same missing prelude source |
| `mir_cfg` | same | Same missing prelude source |
| `mir_enum` | same | Same missing prelude source |
| `native_backend` | same | Same missing prelude source |
| `native_frontend` | `frontend.s:1833:70: index expression expects int index, got 'any'` | Its source list omits `frontend_stages.s`, where the index-producing function is declared to return `int` |

The reference at `mir/program.s:1061` is `std.prelude.char_at`. These scripts explicitly supply source lists to seed `--compile-unit` without the prelude source. A four-compiler minimal comparison is recorded in `artifact/build/native_s_cuda_bridge/phase_a21_diag_828qqy/matrix.json`: seed, stage1 and stage2 reject a qualified `std.prelude` call with the prelude omitted, and accept it when `src/prelude/prelude.s` is explicitly supplied. An installed compiler `s --seed` also reproduces the missing-std error. The installed compiler does not accept the direct native `--compile-unit` interface; its initial usage-error attempts are not compiler semantic results. This demonstrates source-closure isolation, not a need for broad implicit imports. It does not establish that the full original tests previously passed under stage1 or that the current seven suites will pass after only one dependency is supplied.

For the eighth failure, `frontend.s:1705` assigns `function_index := compiler_stage7_type_environment_lookup_function(...)`; that function is defined with return type `int` in omitted `frontend_stages.s:114`. The seed parser builds an `AST_INDEX_EXPR` containing `s.function_names` and `function_index`. In `src/cmd/compile/seed/semantic/analyzer.c`, an unresolved call receives `TYPE_ANY`; the inferred local keeps that type, and the AST index check explicitly requires `int`. Thus the seed reports `any` at the use even though the missing function's real declared result is `int`; no evidence suggests that the original intended index is actually an `any` value. Adding only `frontend_stages.s` to the original isolated compile removes this diagnostic and exposes the missing `std` error; adding prelude as well exposes a separate `frontend_test.s:134:51` error, `index expression requires array or string, got 'int'`. Neither run reached MIR lowering, so no MIR result is claimed for the original failing source.

The minimal index sample reproduces the exact `any` diagnostic in seed when a function declaration is omitted and compiles when a declaration returning `int` is included. Stage1 and stage2 instead reject the missing function directly as an undefined identifier and compile the declaration-present case. `s --seed` reproduces the seed error. The reusable matrix is `test/native-s-cuda-bridge/bootstrap-recovery/phase_a2_1/check_dependencies.py`; its 12 expected outcomes passed and its exact commands, compiler hashes and full diagnostics are in `/app/shuwen/neurx/artifact/build/native_s_cuda_bridge/phase_a21_diag_828qqy/s-phase-a21-yko55_4y/summary.json`. Sample sources are alongside the script.

## Additional isolation results

1. Adding prelude to `program-ir` permits compilation but its seed-hosted executable fails `unknown function: mir_program_enums_error`. The isolated source list omitted `mir/program_enum.s`, which defines that function. Adding the enum module removes that error and exposes the next one. Classification: missing test dependency, independently demonstrated; not an external-call ABI failure.
2. With prelude and enum supplied, `program-ir` and the separately isolated `function-ssa` metadata test initially fail at seed-hosted runtime with `unknown arg value: t603.successors`. Their MIR block fixtures omitted `successors`. Explicitly initializing it in an isolated `program-ir` fixture moved execution to a missing `ins.field_names`; explicitly initializing that and the test function's external metadata produced a complete `program-ir` PASS. An isolated SSA fixture with corresponding explicit defaults passed its MIR call-metadata test, then exposed an independent `duplicate value: sample.main` / `MIR to SSA preservation assertion failed` in `lower_test`. This isolates the first error to missing fixture fields interacting with seed-hosted record value resolution; it does not establish the cause of the subsequent SSA assertion.
3. The prelude-supplied `native-codegen` generator initially fails at seed-hosted runtime with `unknown left operand 'call.external' in op: CMP_NE`. Its call fixtures omit external metadata. Explicitly initializing call metadata in an isolated copy moved failure to omitted `target.external_library`; initializing the target function metadata too made the complete native-codegen script pass, including its register/stack, ELF and standalone checks. This identifies missing fixture metadata interacting with seed-hosted record value resolution. The original test remains unchanged and fails.
4. Frontend source closure with both stages and prelude reaches the separate array/string-vs-`int` error mentioned above. Classification: further seed semantic/type-inference or test-source issue; root cause **unresolved**.
5. The isolated SSA `lower_test` emits `duplicate value: sample.main` after preceding dependencies and omitted fixture fields were supplied. Whether the cause lies in the test fixture, the seed-hosted runtime, MIR-to-SSA lowering, or SSA validation remains **unresolved**; it was not treated as a stage2 failure.

Full original logs and isolation probes are in `artifact/build/native_s_cuda_bridge/phase_a2_20261204_pcozd5/adapted_suites/` and `artifact/build/native_s_cuda_bridge/phase_a21_diag_828qqy/`. No borrow or type checks were weakened, and the S compiler sources were not changed during A.2.1.

## Gates

| Gate | Result |
| --- | --- |
| A stage2 completes | PASS |
| B executable validation | PASS; version flag provides usage only |
| C seven std failures classified | PASS for missing source closure; full suites remain failing |
| D any index reproduced and explained | PASS at seed AST/type-check boundary |
| E additional isolation errors classified | PARTIAL: omitted-field failures isolated; further SSA and frontend errors unresolved |
| F integer external calls continue passing | PASS on new stage2 |
| G evidence | PARTIAL pending unresolved isolation errors and comprehensive suites |

Phase A overall remains PARTIAL. Stage4 completion and stage2/3/4 convergence, complete compiler regression acceptance and L1–L7 native CUDA acceptance are not established.
