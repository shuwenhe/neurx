# Automatic quarantine shutdown

HEAD `fb87d220c60c88f7c6e261c3b53f5432d2c1a126`; modified/untracked working tree `phase544_source_status.txt`; tracked diff `phase544_tracked.diff`; selected hashes `phase544_source.sha256`. Production SHA256 `1e7ba8430c19efa3a7c9ee87065b2711f611b3a4e6a23697df944825528ed9d6`, test gateway `2d0108b506c01929aec87f4e38124fea06e38e01336af61299fb43885cb8a04e`, component binary `/tmp/neurx544_mrope_test` SHA256 `13d769ce5c1f17d60b9d7afcc8e8ecf754868caaa8169baa1a62c783cfb43203`. RTX 4060 Ti 16 GiB, driver 580.196.07. `make build-openai-gateway` exit 0, `phase544_final_production_build.log`; `python3 tests/inference_server/phase53_build_injection.py` exit 0, `phase544_injection_build.log`.

NOT RUN: Automatic shutdown is not implemented. Quarantine blocks session reuse but operator-driven shutdown remains necessary; no timeout or automatic restart is claimed.

## MoE continuation

HEAD `fb87d220c60c88f7c6e261c3b53f5432d2c1a126`; modified/untracked working tree `phase544_moe_source_status.txt`; diff `phase544_moe_tracked.diff`; selected source hashes `phase544_moe_source.sha256`. Production SHA256 `da8c864d8ff1b97e8f6ad2d436bbe61de3040d1e1561ef8d9420ed74a1336933`, test gateway `856cee2d57610720cdd44611ca5e9feba673a3cbdf686ec1e8acc0cc37901431`, component binary `/tmp/neurx544_moe_test` hash `b729ef657ee36ce5a6191986878626d267eed3d988932bd610324f5ffe403cce`; RTX 4060 Ti 16 GiB, driver 580.196.07. `make build-openai-gateway` and `python3 tests/inference_server/phase53_build_injection.py` each exit 0; `phase544_moe_production_build.log`, `phase544_moe_injection_build.log`, expanded command `phase544_moe_build_command.txt`.

NOT RUN: Automatic quarantine shutdown remains unimplemented. Gateway quarantine and external process shutdown behavior are exercised by the scoped existing test below.
PASS: `python3 tests/inference_server/phase543_retention.py artifact/build/serving_native/neurx_serve_phase53_injection /app/shuwen/model/Qwen3.6-35B-A3B reports/phase5_runtime_safety/phase544_moe_gateway_server.log failure` exit 0; `phase544_moe_gateway_probe.log`, `phase544_moe_gateway_server.log`. This injects cancellation reset failure, not MoE failure.
