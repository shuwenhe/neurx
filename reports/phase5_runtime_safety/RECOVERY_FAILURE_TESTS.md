# Recovery failure tests

HEAD `fb87d220c60c88f7c6e261c3b53f5432d2c1a126`; modified and untracked working tree recorded in `phase541_source_status.txt`, tracked diff in `phase541_tracked.diff`, selected hashes in `phase541_source.sha256`. Production SHA256 `f808caa20e52c9fd1f759b335565948835a9c0f73ed8853cbaa3ebb75fcf0c35`; test-only SHA256 `eda5ff59b557ba43f6e04350cd78ecfc8b8b7bc7e5c4aa3923ab6c945bde55d4`. RTX 4060 Ti 16 GiB, driver 580.196.07.

NOT RUN: Shutdown timeout, failed restart, readiness failure and outstanding-reference recovery. Existing policy requires manual restart; no supervisor is implemented or claimed. Existing model initialization evidence is in `FAILURE_INJECTION_TESTS.md`.

## Phase 5.4.2

HEAD `fb87d220c60c88f7c6e261c3b53f5432d2c1a126`; modified/untracked workspace `phase542_source_status.txt`; selected hashes `phase542_source.sha256`; tracked diff `phase542_tracked.diff`. Production SHA256 `f7975df9f56335b78083887b29ea41fd2ebda061d0026e09a685e727039b061e`; test-only SHA256 `8af414605261938672f3e13da409e814a2211a2d41316e0b29d1ea9fd516cb29`; RTX 4060 Ti 16 GiB driver 580.196.07. Build commands `make build-openai-gateway` and `python3 tests/inference_server/phase53_build_injection.py`, both exit 0; logs `phase542_production_build.log`, `phase542_injection_build.log`; expanded production command `phase542_build_command.txt`.

PASS: `python3 tests/inference_server/phase53_model_load_failure.py artifact/build/serving_native/neurx_serve` exit 0; raw `phase542_model_load_failure.log`. This verifies failed model initialization remains unavailable, not a failed restart orchestration. PENDING: shutdown timeout, restart command failure, readiness failure, outstanding-reference termination and successful controlled retry. No automatic supervisor is claimed.
