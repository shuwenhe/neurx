# S native capability audit — executed scope

NeurX HEAD `a4a39c3ea680b089166675b65fcde070a917fea6` matches the prior verified commit. S source HEAD `88c2b6c6f298d392c5e5c1566983d2941378b228`; the compiler source has a pre-existing modified `native_build.s` and two untracked ABI tests, listed in `s_git_status.log`. `/app/shuwen/s/bin/s --version` reports `dev-88c2b6c6f` and a modified tree. The installed `bin/s_compiler` is dated before the uncommitted source edit, and the existing `.bootstrap/native-imports` stage files alone do not prove that a fresh bootstrap of the current tree succeeds.

| Capability | Result | Evidence and scope |
| --- | --- | --- |
| S native build/execute | PASS | `s_event_model/` builds with native MIR/SSA/amd64 and returns 0 for 64 state pairs; see `s_event_build.log`. |
| S struct and large integer value | PASS | `struct_probe/main.s` builds and executes with a value of 2^40. This is not a C layout/width ABI test. |
| File write/read | PASS | `file_probe/main.s` writes and reads one short text file. Durability, fsync and restart semantics were not tested. |
| Unix socket creation | PASS | `socket_probe/main.s` creates and closes one AF_UNIX socket. Bind, permissions, transport, concurrency, and reconnect were not tested. |
| SQLite external library call | BLOCKED | `sqlite_probe/main.s` fails build with `unresolved external function: main.sqlite_version`; see `sqlite_build.log`. Installed SQLite library exists, but no S SQLite call executed. |
| libc external call | BLOCKED | `libc_probe/main.s` and the existing compiler `test/native-external-abi/libc_labs.s` both fail on the installed compiler with an unresolved external; see `libc_build.log` and `existing_libc_build.log`. The current source backend's `amd64_external_error` describes only `libc`/`c` calls with `int` parameters/results and explicitly excludes pointer/floating ABI. Installed binary/source equivalence is unproven. |
| SQLite pointer ABI, stable C struct layout, allocator ownership, atomics, mutex/condition variable, threads/join, process restart and CUDA ABI | PENDING | No executable interoperability or concurrency test was completed. Syntax/source inspection alone is not evidence of support or non-support. |

## Exact reproduction

```
/app/shuwen/s/bin/s build reports/v1_acceptance_20261220_phase4_13/struct_probe/main.s -o /tmp/neurx-phase413-struct
/tmp/neurx-phase413-struct
/app/shuwen/s/bin/s build reports/v1_acceptance_20261220_phase4_13/socket_probe/main.s -o /tmp/neurx-phase413-socket
/tmp/neurx-phase413-socket
/app/shuwen/s/bin/s build reports/v1_acceptance_20261220_phase4_13/file_probe/main.s -o /tmp/neurx-phase413-file
/tmp/neurx-phase413-file
/app/shuwen/s/bin/s build reports/v1_acceptance_20261220_phase4_13/libc_probe/main.s -o /tmp/neurx-phase413-libc
/app/shuwen/s/bin/s build reports/v1_acceptance_20261220_phase4_13/sqlite_probe/main.s -o /tmp/neurx-phase413-sqlite
```

The two external-call build failures are reproducible with the installed compiler. They do not determine whether the already modified S source could fix libc calls after a new compiler build. The SQLite boundary still needs non-libc library linkage and pointer-safe C ABI, then actual SQLite transaction tests. No compiler fix or regression suite was completed in this phase; use an isolated compiler build preserving existing work before deciding how to implement the missing capabilities.

## Isolated compiler follow-up

A temporary copy of the S checkout—including the user's pre-existing uncommitted libc work—was built with `make compiler` in `/tmp/neurx-phase413-s-build`; the original checkout and installed compiler were not changed. With that baseline isolated build, `libc_probe/main.s` compiled and ran successfully. Its SQLite probe failed with `amd64: unsupported external calling convention: main.sqlite_version`. Thus the installed compiler's libc failure was a stale-binary issue for this probe, not proof that the modified S source cannot support libc.

A small **S-source-only prototype** in the temporary copy extends this existing integer-call ABI subset to select SQLite during lowering, validation and linking. Preserved sources and diffs relative to the user's existing S checkout are in `s_compiler_prototype/`. After rebuilding the isolated compiler, `sqlite_init_probe/main.s` successfully called `sqlite3_libversion_number`, `sqlite3_initialize` and `sqlite3_shutdown`; the libc probe, event-model matrix, socket and file probes also built and executed successfully. This is a scoped Linux/amd64 integer ABI/linking experiment, not general SQLite interoperability or a full compiler regression suite.

The compile-only `sqlite_pointer_probe/main.s` tries to declare a SQLite-handle pointer parameter and fails with `unproven reference parameter: main.sqlite_close.db (&mutmain.Handle)` (`sqlite_pointer_build.log`). It is deliberately not executed: its dummy pointer is not a valid SQLite handle. The current backend also documents that external pointer parameters are outside its supported C ABI subset. Safe SQLite open/close, transactions, strings, returned handles, lifetime and error handling therefore remain blocked. Further work must implement and test pointer-safe external ABI and SQLite transactions in S without modifying existing user changes. No C, Python or C++ fallback was used to implement the new functionality.
