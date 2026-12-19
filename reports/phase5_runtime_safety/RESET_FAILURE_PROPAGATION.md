# Reset failure propagation

HEAD `fb87d220c60c88f7c6e261c3b53f5432d2c1a126`; modified and untracked working tree recorded in `phase541_source_status.txt`, tracked diff in `phase541_tracked.diff`, selected hashes in `phase541_source.sha256`. Production SHA256 `f808caa20e52c9fd1f759b335565948835a9c0f73ed8853cbaa3ebb75fcf0c35`; test-only SHA256 `eda5ff59b557ba43f6e04350cd78ecfc8b8b7bc7e5c4aa3923ab6c945bde55d4`. RTX 4060 Ti 16 GiB, driver 580.196.07.

PASS: `python3 tests/inference_server/phase53_nonstream_failure.py artifact/build/serving_native/neurx_serve_phase53_injection /app/shuwen/model/Qwen3.6-35B-A3B reports/phase5_runtime_safety/phase541_reset_server.log` — exit 0; `phase541_reset_probe.log`, `phase541_reset_server.log`. This existing gateway hook throws before model reset; it is distinct from the synchronization hook but does not establish a failure after successful synchronization within reset. That case remains PENDING.
