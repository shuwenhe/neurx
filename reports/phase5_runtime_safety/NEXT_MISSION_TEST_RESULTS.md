# Next mission test results

Results refer to this mission's run, not previous PASS reports. Logs are in `next_mission_evidence/`. GPU tests were run sequentially with their scripts' admission checks. The GPU was an NVIDIA RTX 4060 Ti.

| Check | Status | Evidence and scope |
| --- | --- | --- |
| Default legacy API negative compilation | PASS | `legacy-red.log` reproduced exposure before the change; `legacy-green-final.log` verifies all eight methods and raw submit unavailable by default and rejects production/test flag combination. The test-only flag remains deliberately available. |
| Phase 5.7–5.11 scripts after change | PASS | `phase57_attention_run-after.log`, `phase58_run-after.log`, `phase59_run-after.log`, `phase510_run-after.log`, `phase511_run-after.log`: each exited 0. These are scoped tests and do not establish end-to-end acceptance. The Phase 5.11 suite includes real-CUDA independent consumer leases and mRoPE component tests. |
| Compute Sanitizer | BLOCKED | `compute-sanitizer.log`: exit 13, missing `libsanitizer-collection.so`; no device instrumentation took place. This was attempted against the pre-change Phase 5.11 component binary. |
| Actual production gateway and Qwen3.6 acceptance | PENDING | No gateway acceptance run in this mission. The installed gateway SHA-256 is in `baseline-binaries.sha256`; the source change is not present in that existing binary. No acceptance run or corresponding gateway binary hash is claimed. |
| MoE and vision temporary allocation failure paths, cancellation, session destruction, shutdown, actual synchronization fault, repeated inference and recovery | PENDING | Not exercised end to end in this mission. Existing component tests and simulated failures are not substitutes. |
| Host and device race/memory instrumentation beyond the scoped scripts | BLOCKED/PENDING | The Phase 5.11 script ran its host ASan test successfully; device sanitizer startup failed. Complete race and leak coverage was not established. |
