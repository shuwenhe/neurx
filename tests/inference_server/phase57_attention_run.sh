#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
# Refuse to compete with any CUDA process except the verified local display service.
python3 - <<'PY'
import os, subprocess
expected = '/usr/libexec/gnome-remote-desktop-daemon'
lines = subprocess.check_output(['nvidia-smi','--query-compute-apps=pid,process_name,used_memory','--format=csv,noheader'],text=True).strip().splitlines()
for line in lines:
    parts = [x.strip() for x in line.split(',')]
    if len(parts) != 3 or not parts[0].isdigit(): raise SystemExit('unparseable GPU process: '+line)
    pid = parts[0]
    with open('/proc/'+pid+'/cmdline','rb') as f: args = f.read().split(b'\0')
    if parts[1] != expected or os.path.realpath('/proc/'+pid+'/exe') != expected or args != [expected.encode(),b''] or os.stat('/proc/'+pid).st_uid != os.getuid():
        raise SystemExit('unverified GPU process: '+line)
free = int(subprocess.check_output(['nvidia-smi','--query-gpu=memory.free','--format=csv,noheader,nounits'],text=True).strip())
if free < 1024: raise SystemExit('insufficient free GPU memory')
PY
out=$(mktemp -d "${TMPDIR:-/tmp}/neurx-phase57-attention.XXXXXXXX")
printf 'Evidence directory: %s\n' "$out"
for test in phase57_attention_ownership phase544_mrope_retention; do
  nvcc -std=c++17 -O2 -U_FORTIFY_SOURCE -D_FORTIFY_SOURCE=0 --fmad=false -DNEURX_TEST_FAILURE_INJECTION "tests/inference_server/$test.cu" backend/platform/cuda/hybrid_attention_cuda.cu -o "$out/$test" > "$out/$test-build.log" 2>&1
  "$out/$test" > "$out/$test.log" 2>&1
  cat "$out/$test.log"
done
sha256sum "$out"/phase57_attention_ownership "$out"/phase544_mrope_retention
