import json, subprocess, time, pathlib, os
out={}
for name,cmd in [('registry_asan',['/tmp/neurx-runtime-safety-races-asan/neurx_serve']),('registry_ordered',['/tmp/neurx-runtime-safety-races-finalization/neurx_serve']),('scheduler_asan_ubsan',['/tmp/neurx-scheduler-ordered'])]:
 t=time.monotonic(); env=os.environ.copy(); env['ASAN_OPTIONS']='detect_leaks=1:halt_on_error=1'; env['UBSAN_OPTIONS']='halt_on_error=1:print_stacktrace=1'; p=subprocess.run(cmd,capture_output=True,text=True,env=env,timeout=60);out[name]={'command':cmd,'environment':{'ASAN_OPTIONS':env['ASAN_OPTIONS'],'UBSAN_OPTIONS':env['UBSAN_OPTIONS']},'duration_s':round(time.monotonic()-t,3),'exit_code':p.returncode,'stdout':p.stdout,'stderr':p.stderr,'status':'PASS' if p.returncode==0 else 'FAIL'}
 print(name,out[name]['status'],flush=True)
pathlib.Path('reports/v1_acceptance_20261219_phase3/02_host_asan_ubsan.json').write_text(json.dumps(out,indent=2)+'\n')
