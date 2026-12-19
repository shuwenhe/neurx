# Phase 5.4 sanitizer validation

Source HEAD `fb87d220c60c88f7c6e261c3b53f5432d2c1a126`, modified working tree; production binary SHA-256 `817ebf0605574f7c9253fe3913e3b47d8bbd4f9ece9940a1f967b107c389d516`. Hardware: RTX 4060 Ti 16 GiB, driver 580.196.07; host Linux x86-64.

PASS: Host-only `g++ -std=c++17 -g -fsanitize=address -fno-omit-frame-pointer -pthread tests/inference_server/phase54_scheduler_shutdown_test.cpp -o /tmp/neurx_phase54_shutdown_asan && /tmp/neurx_phase54_shutdown_asan`, exit 0; raw log `phase54_shutdown_cpu.log`. This is not device-memory validation.

PENDING: Compute Sanitizer memcheck and racecheck on inference. `/usr/bin/compute-sanitizer` exists; prior runtime startup failure is documented in CUDA_RESOURCE_SAFETY.md. Prior TSan exited 66 due to an unexpected memory mapping; ASLR is enabled (`/proc/sys/kernel/randomize_va_space` = 2), and a cause or safe workaround was not established. No TSan or GPU sanitizer pass is claimed.

## Phase 5.4.1

HEAD `fb87d220c60c88f7c6e261c3b53f5432d2c1a126`; modified/untracked working tree in `phase541_source_status.txt`; selected source hashes `phase541_source.sha256`. Production SHA256 `f808caa20e52c9fd1f759b335565948835a9c0f73ed8853cbaa3ebb75fcf0c35`, test SHA256 `eda5ff59b557ba43f6e04350cd78ecfc8b8b7bc7e5c4aa3923ab6c945bde55d4`. RTX 4060 Ti 16 GiB, driver 580.196.07.

PASS: `g++ -std=c++17 -g -fsanitize=address -fno-omit-frame-pointer -pthread tests/inference_server/phase54_scheduler_shutdown_test.cpp -o /tmp/neurx_phase541_shutdown_asan && /tmp/neurx_phase541_shutdown_asan` — exit 0, `phase541_asan.log`. Host-only; no CUDA device memory claim. Compute Sanitizer and TSan for this revision NOT RUN; prior startup limitations remain documented above.
