#!/usr/bin/env bash
set -u
cd /app/shuwen/neurx
e=reports/phase5_runtime_safety/phase51449_evidence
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
if free < 13824: raise SystemExit('insufficient free GPU memory')
print('PASS GPU admission, free MiB',free)
PY
}
admit
