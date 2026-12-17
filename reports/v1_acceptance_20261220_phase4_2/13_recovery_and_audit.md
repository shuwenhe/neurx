# Recovery and independent accounting audit

**Overall Phase 4.2 and production acceptance: PENDING.** Git HEAD `e80a74b8e613ffd27442d798f051958409e3ec16`. The normal sandbox failed at startup with `bwrap: Can't mkdir /app/.git: Permission denied`. Approved execution succeeded. `id` showed user shuwen uid/gid 1000; `/app` is root:root mode 755, `/app/.git` does not exist, and the actual repository `/app/shuwen/neurx/.git` is shuwen:shuwen mode 775. The configured sandbox mount target under `/app/.git` cannot be created by this user. The actual repository and Git metadata are readable in the approved environment. No permissions or ownership were changed. `findmnt -T /app` showed ext4 mounted read-write at `/`.

The preexisting modified runner and all untracked evidence remained in `git status --short`; the Phase 4 report and 100/100 scoped evidence were read and preserved. The normal sandbox remains broken; the approved execution environment is the recovery path for this work, not a repair of that sandbox.

## Concurrent work

An existing independent process `python3 02_terminal_cancel_100_v2.py` and its child production `neurx_serve` were already running under another session. The GPU reported about 13.1 GiB in use with only 2.8 GiB free. These processes were not stopped, signaled, or modified. The existing script launches its server before creating per-iteration socketpairs, so that server cannot inherit those sockets; its output shows normal completion rather than a controlled terminal barrier. It uses the production binary, not the diagnostic build. Do not treat it as proof of the Phase 4.2 controlled race. Existing scripts, logs, and reports were not edited.

## Independent negative controls

Command:

```
g++ -std=c++17 -pthread -Wall -Wextra -Werror reports/v1_acceptance_20261220_phase4_2/11_existing_tracker_negative.cpp -o /tmp/neurx-phase42-existing-tracker-negative
/tmp/neurx-phase42-existing-tracker-negative
```

Actual output: `duplicate_terminal DETECTED`; `duplicate_cuda_release MISSED OK`; `missing_unregister MISSED OK`; exit 1. The duplicate release is lost because two `std::set::insert` operations leave one entry; the tracker permits zero unregisters. Existing `08_negative_controls.py` hardcodes `DETECTED` and does not test the tracker, so it must not be counted as passing evidence. The existing tracker is not connected to CUDA allocation and release sites, and record reuse by owner/request ID also does not give unique identity per admission. Cleanup is counted before the actual scheduler release/unregistration in some paths. Its source and the existing tests do not justify exactly-once claims.

`12_accounting.h` and `12_accounting_test.cpp` are an isolated, host-only prototype, not wired to the gateway or CUDA. The test first failed to compile as recorded in `12_accounting_red.log`; after implementation, the command below passed a valid lifecycle and negative controls for duplicate terminal transition, duplicate resource release, missing resource release, and missing unregistration:

```
g++ -std=c++17 -pthread -Wall -Wextra -Werror reports/v1_acceptance_20261220_phase4_2/12_accounting_test.cpp -o /tmp/neurx-phase42-accounting-test
/tmp/neurx-phase42-accounting-test
```

A prototype pass does not establish actual model lifecycle safety or CUDA tracking. No Phase 4.2 real-model race was run by this session: doing so while the existing model server holds most GPU memory risks an invalid admission failure or interference. There are real request-time device allocation sites (for example temporary positions in `backend/platform/cuda/hybrid_attention_cuda.cu` and MoE temporaries in `backend/platform/cuda/hybrid_moe_bf16.cu`); session K/V storage must remain distinguished from those allocations. Instrument and validate actual allocation/free sites and correct lifecycle ordering, use unique request/resource identities, then run real negative controls and the 100 controlled HTTP races when GPU capacity is available. Avoid fake zero-resource accounting. Full-model ASan and two-session hardware limitations remain unresolved.
