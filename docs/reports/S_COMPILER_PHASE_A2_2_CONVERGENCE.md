# Phase A.2.2: bootstrap convergence and regression closure

**Overall: PARTIAL.** Stage4 self-compilation completed and stages 2, 3, and 4 are byte-identical. The final acceptance run still fails the seed-hosted `ssa_lower_validation` suite; therefore the full relevant regression gate is not satisfied and Phase A is not PASS.

## Repository safety and provenance

Starting S: `main`, HEAD `7077376555947812469d84d8d28abdc989bea46a`; existing uncommitted compiler changes in `src/cmd/compile/internal/abi/abiutils.s` and `src/cmd/compile/internal/codegen/amd64_program.s` were preserved. Starting NeurX: `main`, HEAD `6f2a61c2fb8833ac20d3b657a09aba04cd4cbae8`, with existing A.2/A.2.1 changes preserved. No branch change, commit, or destructive Git operation. Compiler sources used for bootstrap were not changed during this phase; the 270-file starting SHA-256 manifest passed `sha256sum -c` after stage4. Changes made in S are limited to test harnesses and fixtures described below. `docs/` is ignored in S, so its required acceptance report is present but not shown in ordinary status.

## Stage1 through stage4

All paths below are in `/app/shuwen/neurx/artifact/build/native_s_cuda_bridge/phase_a2_20261204_pcozd5/`. Source revision is S HEAD `7077376555947812469d84d8d28abdc989bea46a` plus the preserved uncommitted compiler changes; source hashes are in `source-hashes-before.log`.

| Stage | Producer and build | Executable SHA-256 | Duration / outcome |
| --- | --- | --- | --- |
| 1 | seed `--compile-native-unit` then `--emit-standalone-amd64` | `7016d6c364c687440acb278122eb5f48fe56c9d9aedc9e316376fb6445c23fa1` | compile 78.68 s; emit 9.91 s; exit 0; historical A.2 run |
| 2 | stage1 `--compile-unit` then `--emit-bin` | `01c7a82b0fb98d789adccd2e3340be8be8e3f7cebb245b067184540b44c79049` | compile 2067.37 s; emit 0.97 s; exit 0; historical A.2 run |
| 3 | stage2 `--compile-unit` then `--emit-bin` | `01c7a82b0fb98d789adccd2e3340be8be8e3f7cebb245b067184540b44c79049` | compile 906.97 s; emit 0.79 s; exit 0; historical A.2.1 run |
| 4 | stage3 `--compile-unit` then `--emit-bin` | `01c7a82b0fb98d789adccd2e3340be8be8e3f7cebb245b067184540b44c79049` | compile 897.87 s, 99% CPU, 2135292 KiB peak RSS; emit 0.83 s; exit 0; completed in this phase |

Build commands and source inputs are recorded in `stageN_command.txt` and `sources`; logs, exit codes, resource measurements, ELF headers, symbol/relocation output and execution results are alongside them. Stage4 is executable, statically linked ELF64 x86-64 SYSV. `verify_true_selfhost.sh` and the official `selfhost-execution.sh` tests both passed. These compiler binaries return usage for `--version`, so identity is supported by provenance, ELF verification and successful source-dependent compilation and execution, not a version string.

Actual `cmp` of stage2 vs stage3 and stage3 vs stage4 returned 0 for both binaries and `.sasm`. All three `.sasm` files have SHA-256 `2766a2ee0285dbfea11ac02ec24eb2c50cc4467eb3add9909f4878eb4cf70781`. Stage1 has a different executable hash and was not claimed byte-identical to them. Stage4 was the earlier queued task; PID 418678 / PPID 418677 was observed at 10m12s, 99.9% CPU, 938752 KiB, generating code, and was not interrupted.

## Frontend and test fixtures

The seven seed-hosted `std` errors were caused by missing prelude sources in test harness source lists. The missing frontend function declaration caused seed to infer `any`; `frontend_stages.s` supplies its actual `int` return. Those sources plus required MIR enum declarations were added to the relevant harnesses. MIR and SSA test fixture records now explicitly initialize fields used by the seed-hosted executor; the four canonical MIR harnesses include prelude.

The remaining `frontend_test.s:134` array diagnostic had a distinct cause: a missing semicolon after the `rejected` array caused seed to parse the following assignment as part of the expression. Adding the semicolon allows type checking to proceed. In minimal independent samples, seed and stages 1, 2 and 3 all accept integer indexes and reject string indexes; no type check was weakened. The next frontend failure, `void call lost`, was a mismatched fixture: `effect() ()` explicitly returns unit, while the unchanged assertion requires a void call. Changing the test program to `effect() {}` makes the test input match that assertion. The original frontend script then passed.

The SSA test's former assertion that a `bool` parameter must be unsupported was stale: MIR supports bool, and native execution observed successful lowering. It now asserts successful lowering and preservation of the `bool` parameter type; the other negative-input checks remain. Program IR and native-codegen fixtures initialize the omitted call/function metadata and empty record fields identified by isolated probes. See the Git diff for exact changes.

## SSA duplicate value: remaining blocker

In the seed-hosted `function-ssa/lower_test`, the error is an SSA **value-ID** collision, not a duplicate function symbol. A diagnostic copy of the validator identified value ID 17 at output position 1, while the parameter also has ID 17. Instrumentation in the lowering loop observed MIR's first instruction with result ID 0 and the immediately appended SSA value with ID 0; the later validation reports ID 17. This narrows divergence to retained values or their reading between construction and validation, but the exact seed-host record/value resolution defect is not yet proven. A small record-array append sample passes, so there is no claim that all arrays of records are broken.

The same full preservation assertion, compiled by seed into a standalone native executable, passed; the seed-hosted executable failed `duplicate value: sample.main`. After fixing the stale bool assertion, the entire identical lower-test fixture passed in standalone native execution, including sparse IDs, void calls and negative cases. This comparison classifies the observed failure to the seed-hosted execution route but does not prove that the failure is purely a test-harness defect or identify a safe seed runtime fix. Direct stage1/2/3 attempts to compile the isolated module set encountered `canonical semantic:7:5: e3008: return type mismatch` before reaching SSA; they are not passing SSA comparisons. No duplicate check was disabled and the seed-hosted failure remains visible.

## Final stage4 acceptance results

`S_COMPILER=<stage4> test/native-s-cuda-bridge/bootstrap-recovery/accept_phase_a.sh` wrote `artifact/build/native_s_cuda_bridge/phase_a2_accept_9ZDoQg/summary.json`. The script returns 1 because `ssa_lower_validation` fails. Every other individually recorded item in this run passed, including lexer, parser, semantic/type checks, external metadata, program IR, all four canonical MIR suites, SSA interface, AMD64 backend, native frontend, borrow/alias and combined escape/effect/forged-IR checks. This is the script's recorded suite, not proof that every compiler test or lifetime case in the repository was run.

Stage4 native S source-to-object/C-link execution passed for counts 0 through 8; 2–5 are now covered by the new positional `phase_a_counts` fixture, and 0, 1, 6–8 by the earlier fixtures. Signed C `int` limits, negative returns, stack arguments, stack alignment, callee-saved registers, undefined ELF symbols and `R_X86_64_PLT32` relocations passed. Unsupported floating signatures and invalid external names were rejected. These are S-generated objects linked and run under a C harness, not native S-to-CUDA tests. Pointer, float, aggregate, 64-bit C integer, dynamic library and CUDA ABI remain outside the verified subset.

## Gates

| Gate | Status |
| --- | --- |
| A stage4 self-compilation | PASS |
| B stage1 → stage4 chain and stage2/3/4 convergence | PASS |
| C SSA duplicate-value cause | PARTIAL: seed-hosted divergence isolated; exact cause unresolved |
| D frontend array-index cause | PASS: fixture semicolon and missing source dependencies; invalid indexes still rejected |
| E relevant regression suites | FAIL: seed-hosted `ssa_lower_validation` |
| F integer external-call cases | PASS for tested C `int` subset |
| G reports | PASS as an evidence record; unresolved gates are explicitly retained |

Raw comparison, diagnostic source copies, logs and per-test results: `artifact/build/native_s_cuda_bridge/phase_a22_diag_TcP8y8/`. No Phase B, shared-library loading, CUDA, PQC or NeurX production inference changes were made.
