# GPU inference benchmark

**NOT TESTED:** prefill latency, TTFT, decode tokens/s, GPU utilization and CPU/GPU comparisons. There is no complete GPU generation path, and component tests combine CPU validation and GPU work; their wall time would not be a comparable inference benchmark. No acceleration claim is made.

**PASS, transfer accounting scoped to the test:** the two-layer baseline reads 32 bytes of routing IDs and transfers no intermediate activation to host. The cached two-pass test reads 64 routing-ID bytes. Eight first-pass cache misses transfer 48,955,392 expert bytes; eight subsequent hits add no expert-cache transfer. This excludes shared experts and other model weights. Device free-memory samples appear in logs, but are not peak-VRAM measurements because temporary weight buffers have already been released. Peak RSS and peak VRAM are **NOT TESTED**.

Environment at start: NVIDIA GeForce RTX 4060 Ti, 16,380 MiB, driver 580.196.07, nvcc 12.0.140. Git HEAD `2232252695703275277ffcb4bcf063dcc0152fe2`; phase 0.2/0.4 sources and ledger edits already existed as uncommitted work. Test binaries are created in isolated temporary directories, with SHA-256 in the test logs.
