# Binary provenance

Implemented: PASS. Unit tested: PASS (scoped). Production integration tested: PASS (scoped). Real-model tested: PASS (scoped). GPU validated: PENDING. Production accepted: PENDING.

HEAD `fb87d220c60c88f7c6e261c3b53f5432d2c1a126`, branch `main`; the working tree was modified and included untracked files. `phase53_source_status.txt`, `phase53_tracked_source.diff`, and `phase53_source.sha256` record the reviewed tracked changes and key untracked source hashes. `sha256sum -c reports/phase5_runtime_safety/phase53_source.sha256` exited 0 after the build. The earlier `12c492ba...` binary cannot be tied to a complete source snapshot and does not validate this source.

Production build `make build-openai-gateway` exited 0; exact expanded commands are in `phase53_build_command.txt`, raw output in `phase53_verified_production_build.log`. Production SHA-256 `817ebf0605574f7c9253fe3913e3b47d8bbd4f9ece9940a1f967b107c389d516`. GCC 11.5.0, GNU ld 2.42, CUDA nvcc 12.0.140; build emitted two existing unused-function warnings. Test-only binary built by `python3 tests/inference_server/phase53_build_injection.py` exited 0, SHA-256 `de33b63bc6f4705320c687a217a123e7a064fa35bcba3917462cf96eb1233d9c`; exact command and output `phase53_verified_injection_build.log`. Only that test binary contains the compiled failure injection.

Model `/app/shuwen/model/Qwen3.6-35B-A3B`: config SHA-256 `93a4693fa9d8392fbfccd4b3c9873f4bfdcb14fdede978b123d07d19675efe99`; safetensors index SHA-256 `41b9356101ebf8e7519e150dc811f80c4226e727301fbb032b890f006ed0be83`. These are not full weight-shard hashes. Runtime uses context 2048, chunk 64, 12 GiB session budget, 512 MiB headroom; serialized shared session. Hardware: RTX 4060 Ti, 16380 MiB, driver 580.196.07.

`phase53_tests.sha256` fingerprints the Phase 5.3 test scripts and CPU tests; `phase53_verified_binaries.sha256` records both final binaries. Earlier results using hashes `33604d28...`, `b3f7f171...`, and `ebee7e38...` are historical and do not establish validation of the final binary.
