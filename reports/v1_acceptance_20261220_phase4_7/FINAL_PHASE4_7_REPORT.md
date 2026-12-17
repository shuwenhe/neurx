# Phase 4.7 — interim diagnostic transport evidence

**Overall PENDING; production acceptance is not established.** HEAD `e80a74b8e613ffd27442d798f051958409e3ec16`. Earlier reports and user modifications were preserved; production gateway and scheduler sources are unchanged. The unrelated model server remained active and the GPU had approximately 2.8 GiB free, so no competing model server or real-model race was started.

## Event export

`event_transport.h`, `unified_events.h`, `diagnostic_gateway.cpp` and `request_scheduler.h` are isolated diagnostic prototypes; `gateway.diff` and `scheduler.diff` compare against production. They can export versioned records over a parent-inherited Unix `SOCK_SEQPACKET` socket without a public endpoint. Records include sequence, request/owner identity, source, kind, result and monotonic time. Sends are nonblocking and failures are counted in-process. The stream retains at most 4096 snapshots, but the scheduler's separate event vector remains unbounded. See `01_event_transport_design.md` for security, ABI and delivery limitations.

`03_event_ordering.json`: **scoped PASS** for four native scheduler events exported from a diagnostic child. `14_event_transport_stress.json`: **scoped PASS** that 10,000 attempted sends with an unread small buffer returned promptly and reported failures; it is not a successful-delivery test. `transport_test.cpp`: **scoped PASS** for one acknowledged event and controller disconnect detection.

`02_controller_event_export.json`: **FAIL**. The controller acknowledged events while reading actual host registry observations, received only 167 and then saw connection reset when the diagnostic process exited. There is no exported final sender count or end-of-stream handshake; possible loss and acknowledgment/shutdown interactions are not resolved. `02_controller_event_export_noack.json`: **scoped PASS** for a separate larger-buffer control that received 415 contiguous actual registry observations without acknowledgments. This control deliberately does not validate acknowledgment or reliable delivery. Both tests call diagnostic Runtime methods directly; neither issues HTTP requests.

The transport prototype lacks reliable final delivery status, replay/reconnect, robust shutdown and protection against unbounded growth in the scheduler's separate vector. Nonblocking send failures and in-memory drop counts are not yet reliably exported to the controller. Producer-side allocation and locking could affect inference and have not been proven harmless. Thus the transport does not meet the required delivery or production-semantics guarantees.

## Lifecycle and safety acceptance

The complete unified invariant checker, all 15 integrated fault controls and checker-disabled controls, complete cancellation/cleanup instrumentation, and all requested HTTP scenarios remain **PENDING**. The prior host checker and scheduler-only tests do not establish them. No CUDA resource events were fabricated; `16_cuda_integration_design.md` is a source-level preparation note. Real GPU validation is **BLOCKED** by the independent GPU workload and also **PENDING** the missing diagnostic integration.

`15_tsan_results.json`: **BLOCKED**. The previously built minimal independent TSan control again exited 66 with `unexpected memory mapping`; compiler, kernel, runtime linkage, ASLR and cgroup details are recorded. This establishes a reproducible startup failure, not its root cause. Ordinary host tests do not substitute for TSan.

## Reproduction

```
g++ -std=c++17 -pthread -Wall -Wextra -Werror reports/v1_acceptance_20261220_phase4_7/transport_test.cpp -o /tmp/neurx-phase47-transport
/tmp/neurx-phase47-transport
g++ -std=c++17 -pthread -Wall -Wextra -Werror reports/v1_acceptance_20261220_phase4_7/transport_scheduler_test.cpp -o /tmp/neurx-phase47-scheduler-export
/tmp/neurx-phase47-scheduler-export
g++ -std=c++17 -pthread -Wall -Wextra -Werror reports/v1_acceptance_20261220_phase4_7/transport_stress.cpp -o /tmp/neurx-phase47-stress
/tmp/neurx-phase47-stress
bash reports/v1_acceptance_20261220_phase4_7/build_host.sh
python3 reports/v1_acceptance_20261220_phase4_7/controller_test.py
python3 reports/v1_acceptance_20261220_phase4_7/controller_noack_test.py
```

Next priority: fix and test acknowledgment/backpressure/shutdown with explicit end-of-stream counts and loss detection, then bound all queues and verify diagnostics cannot change inference behavior. Complete the unified checker and actual cancellation/cleanup hooks before running the HTTP matrix or making any resource-safety claim.
