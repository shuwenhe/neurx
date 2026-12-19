# GPU validation

HEAD `fb87d220c60c88f7c6e261c3b53f5432d2c1a126`; modified/untracked working tree in `phase541_source_status.txt`; selected source hashes `phase541_source.sha256`. Production SHA256 `f808caa20e52c9fd1f759b335565948835a9c0f73ed8853cbaa3ebb75fcf0c35`, test SHA256 `eda5ff59b557ba43f6e04350cd78ecfc8b8b7bc7e5c4aa3923ab6c945bde55d4`. RTX 4060 Ti 16 GiB, driver 580.196.07.

PASS: `python3 tests/inference_server/phase52_model_cancellation.py artifact/build/serving_native/neurx_serve /app/shuwen/model/Qwen3.6-35B-A3B reports/phase5_runtime_safety/phase541_production_server.log` — exit 0; raw `phase541_production_probe.log` and `phase541_production_server.log`. Four responses returned hello, cancellation was accepted and returned 409, later requests succeeded, process exited 0. This was a fresh production process after test-only failure processes exited. NOT RUN: genuine hardware synchronization failure, active-cleanup shutdown, and separate post-shutdown restart acceptance.
