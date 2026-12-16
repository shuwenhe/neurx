#!/bin/sh
exec setarch x86_64 -R /tmp/neurx-v1-task2-1-r6-tsan/neurx_serve "$@"
