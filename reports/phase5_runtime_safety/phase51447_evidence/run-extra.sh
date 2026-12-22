#!/usr/bin/env bash
set -u
cd /app/shuwen/neurx
e=reports/phase5_runtime_safety/phase51447_evidence
admit() {
python3 - <<'PY'
import os, subprocess
expected = '/usr/libexec/gnome-remote-desktop-daemon'
for line in subprocess.check_output(['nvidia-smi','--query-compute-apps=pid,process_name,used_memory','--format=csv,noheader'],text=True).strip().splitlines():
    f = [x.strip() for x in line.split(',')]
    if len(f) != 3 or not f[0].isdigit(): raise SystemExit('unparseable GPU process '+line)
    pid = f[0]
    with open('/proc/'+pid+'/cmdline','rb') as cmd: argv = cmd.read().split(b'\0')
    if f[1] != expected or os.path.realpath('/proc/'+pid+'/exe') != expected or argv != [expected.encode(),b''] or os.stat('/proc/'+pid).st_uid != os.getuid(): raise SystemExit('unverified GPU process '+line)
free = int(subprocess.check_output(['nvidia-smi','--query-gpu=memory.free','--format=csv,noheader,nounits'],text=True).strip())
if free < 1024: raise SystemExit('insufficient free GPU memory')
print('PASS GPU admission, free MiB',free)
PY
}
admit > "$e/numerics-admission.log" 2>&1 || exit 1
timeout 60 /tmp/phase51446-numerics > "$e/numerics.txt" 2> "$e/numerics-stderr.txt"
printf '%s\n' "$?" > "$e/numerics.exit"
cmp "$e/numerics.txt" reports/phase5_runtime_safety/phase5142_evidence/numerics-after.txt > "$e/numerics-compare.log" 2>&1
printf '%s\n' "$?" > "$e/numerics-compare.exit"
admit > "$e/compute-sanitizer-admission.log" 2>&1 || exit 1
timeout 45 setarch "$(uname -m)" -R compute-sanitizer --target-processes all --injection-path /usr/lib/nvidia-cuda-toolkit/compute-sanitizer --tool memcheck --error-exitcode 99 /tmp/phase51446-numerics > "$e/compute-sanitizer.log" 2>&1
printf '%s\n' "$?" > "$e/compute-sanitizer.exit"
for test in cuda-authorization attention-commit transaction-ledger-lock transaction-quarantine-race phase51442_failures phase51442_record_failure phase51442_multi_dependency; do
  admit > "$e/$test-admission.log" 2>&1 || exit 1
  timeout 30 "/tmp/phase51446-$test" > "$e/$test.log" 2>&1
  printf '%s\n' "$?" > "$e/$test.exit"
done
