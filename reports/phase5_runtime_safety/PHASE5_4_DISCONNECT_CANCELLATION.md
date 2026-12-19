# Disconnect cancellation

Implemented: PENDING. Unit tested: PASS for full hangup and half-close using a Unix socket pair. Integration tested: PENDING. GPU validated: NOT RUN. Production accepted: PENDING.

Socket error polling now recognizes POLLHUP as well as errors and maps observed disconnects to the same lifecycle cancellation state. The worker checks between inference calls and performs reset itself. A TCP FIN may appear as readable EOF without POLLHUP and cannot be treated as definitive disconnection without breaking legitimate half-close behavior; detection is therefore not fully reliable before a response write. Prefill cannot be interrupted inside the model call. Actual queued, prefill, decode, post-completion and shutdown disconnect scenarios remain unverified. Test: `cc -std=c11 -D_POSIX_C_SOURCE=200809L -Wall -Wextra -Werror tests/inference_server/socket_disconnect_test.c src/serving/native/serving_socket.c -o /tmp/neurx_socket_test && /tmp/neurx_socket_test`.
