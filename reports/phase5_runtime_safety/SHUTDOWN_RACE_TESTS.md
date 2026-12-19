# Shutdown race tests

Source HEAD `fb87d220c60c88f7c6e261c3b53f5432d2c1a126`, modified working tree; production binary SHA-256 `817ebf0605574f7c9253fe3913e3b47d8bbd4f9ece9940a1f967b107c389d516`. Hardware: RTX 4060 Ti 16 GiB, driver 580.196.07; host Linux x86-64.

PASS: `g++ -std=c++17 -pthread -Wall -Wextra -Werror tests/inference_server/phase54_scheduler_shutdown_test.cpp -o /tmp/neurx_phase54_scheduler_shutdown_test && /tmp/neurx_phase54_scheduler_shutdown_test`, exit 0; raw log `phase54_shutdown_cpu.log`. Four queued acquisitions were observed before concurrent shutdown calls, all returned stopped, and a subsequent acquisition was rejected. This tests the production scheduler class only.

PENDING: Real gateway shutdown while RESETTING or QUARANTINED, outstanding references, active CUDA work, and bounded process termination. This test does not establish those outcomes.
