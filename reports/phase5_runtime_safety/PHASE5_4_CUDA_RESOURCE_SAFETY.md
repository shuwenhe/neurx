# CUDA resource safety
Status: PENDING. The session owns device buffers and the stack; request-specific allocation/release accounting and exceptional-path synchronization remain unproven. ASan, TSan, Compute Sanitizer and race checking: NOT RUN in this run. Availability of compute-sanitizer alone is not a passing result.
