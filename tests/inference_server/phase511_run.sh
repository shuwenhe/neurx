#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
out=$(mktemp -d "${TMPDIR:-/tmp}/neurx-phase511.XXXXXXXX")
printf 'Evidence directory: %s\n' "$out"
tests/inference_server/phase511_legacy_guard.sh
g++ -std=c++17 -g -pthread tests/inference_server/phase510_lease_race_test.cpp -o "$out/race"
"$out/race"
g++ -std=c++17 -g -fsanitize=address -fno-omit-frame-pointer -pthread tests/inference_server/phase510_lease_race_test.cpp -o "$out/race-asan"
"$out/race-asan"
gpu_guard() {
python3 - <<'PY'
import os,subprocess
expected='/usr/libexec/gnome-remote-desktop-daemon'
for line in subprocess.check_output(['nvidia-smi','--query-compute-apps=pid,process_name,used_memory','--format=csv,noheader'],text=True).strip().splitlines():
    f=[x.strip() for x in line.split(',')]
    if len(f)!=3 or not f[0].isdigit(): raise SystemExit('unparseable GPU process '+line)
    pid=f[0]
    with open('/proc/'+pid+'/cmdline','rb') as cmd: argv=cmd.read().split(b'\0')
    if f[1]!=expected or os.path.realpath('/proc/'+pid+'/exe')!=expected or argv!=[expected.encode(),b''] or os.stat('/proc/'+pid).st_uid!=os.getuid(): raise SystemExit('unverified GPU process '+line)
free=int(subprocess.check_output(['nvidia-smi','--query-gpu=memory.free','--format=csv,noheader,nounits'],text=True).strip())
if free<1024: raise SystemExit('insufficient GPU memory')
PY
}
nvcc -std=c++17 -O2 -U_FORTIFY_SOURCE -D_FORTIFY_SOURCE=0 -Xcompiler=-pthread tests/inference_server/phase511_multilease.cu -o "$out/multilease"
gpu_guard
timeout 90 "$out/multilease"
nvcc -std=c++17 -O2 -U_FORTIFY_SOURCE -D_FORTIFY_SOURCE=0 --fmad=false -DNEURX_TEST_FAILURE_INJECTION -DNEURX_PRODUCTION_LEDGER_ENFORCEMENT tests/inference_server/phase511_attention_leases.cu backend/platform/cuda/hybrid_attention_cuda.cu -o "$out/attention"
gpu_guard
timeout 90 "$out/attention"
sha256sum "$out/multilease" "$out/attention"
