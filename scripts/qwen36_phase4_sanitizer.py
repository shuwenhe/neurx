import subprocess,time,pathlib,os,signal,json
p=pathlib.Path('/tmp/neurx_native_multimodal_phase4');root=pathlib.Path('/app/shuwen/neurx');b=p/'qwen35_vision_chat';model='/app/shuwen/model/Qwen3.6-35B-A3B';image='/tmp/neurx_native_multimodal_phase2/red.png';budget=1200
# The small legacy MRoPE unit runs before the long sanitizer jobs, with no other GPU workload.
with (p/'mrope_unit.log').open('w') as f:
 build=subprocess.run(['nvcc','-std=c++17','-O2','-arch=sm_89',str(root/'test/native-construction/qwen35_mrope_test.cu'),'-o',str(p/'mrope_unit')],stdout=f,stderr=subprocess.STDOUT)
 if build.returncode==0:
  run=subprocess.run([str(p/'mrope_unit')],stdout=f,stderr=subprocess.STDOUT)
  print('mrope_unit_exit',run.returncode,file=f)
 else: print('mrope_build_exit',build.returncode,file=f)
for tool in ('memcheck','initcheck'):
 cmd=['python3','scripts/run_cuda_sanitizer.py','--tool',tool,'--',str(b),'--native-image',model,image,'1','65536']; start=time.monotonic(); log=p/('full_'+tool+'.log'); progress=p/('full_'+tool+'_progress.log')
 with log.open('w') as f, progress.open('w') as g:
  proc=subprocess.Popen(cmd,cwd=root,stdin=subprocess.PIPE,stdout=f,stderr=subprocess.STDOUT,text=True,start_new_session=True);proc.stdin.write('What is the dominant color in this image? Answer with one word.\n');proc.stdin.close()
  timed_out=False
  while proc.poll() is None:
   now=time.monotonic();q=subprocess.run(['nvidia-smi','--query-gpu=utilization.gpu,memory.used','--format=csv,noheader'],text=True,capture_output=True);ps=subprocess.run(['ps','-eo','pid,ppid,time,etime,args'],text=True,capture_output=True);relevant=' | '.join(x.strip() for x in ps.stdout.splitlines() if str(b) in x or 'compute-sanitizer --injection' in x);g.write(f'elapsed_s={now-start:.1f} gpu={q.stdout.strip()} processes={relevant}\n');g.flush()
   if now-start>budget:
    timed_out=True;os.killpg(proc.pid,signal.SIGTERM)
    try:proc.wait(10)
    except subprocess.TimeoutExpired:os.killpg(proc.pid,signal.SIGKILL)
    break
   time.sleep(10)
  rc=proc.wait()
 text=log.read_text();result={'tool':tool,'elapsed_s':time.monotonic()-start,'timeout_budget_s':budget,'timeout':timed_out,'exit':rc,'error_summary_zero':'ERROR SUMMARY: 0 errors' in text,'log':str(log),'progress':str(progress),'status':'PASS' if rc==0 and 'ERROR SUMMARY: 0 errors' in text else 'NOT VERIFIED' if timed_out else 'FAIL'};(p/('full_'+tool+'_result.json')).write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result),flush=True)
