import json,subprocess,time,pathlib,threading
P=pathlib.Path(__file__).parent;cmd=['/tmp/neurx-runtime-safety-two-session-marked/neurx_serve','/app/shuwen/model/Qwen3.6-35B-A3B'];start=time.monotonic();samples=[];stop=threading.Event()
def sample():
 while not stop.is_set():
  r=subprocess.run(['nvidia-smi','--query-gpu=memory.used,memory.free','--format=csv,noheader,nounits'],capture_output=True,text=True);samples.append({'elapsed_s':time.monotonic()-start,'gpu_global_mib':r.stdout.strip()});stop.wait(2)
t=threading.Thread(target=sample);t.start()
try:
 r=subprocess.run(cmd,text=True,capture_output=True,timeout=900);result={'command':cmd,'exit_code':r.returncode,'stdout':r.stdout,'stderr':r.stderr,'duration_s':time.monotonic()-start,'status':'PASS' if r.returncode==0 else 'FAIL'}
except subprocess.TimeoutExpired as e:result={'command':cmd,'status':'BLOCKED','reason':'timeout after 900s','duration_s':time.monotonic()-start}
finally:stop.set();t.join();result['gpu_samples']=samples
with (P/'two_session_marked_result.json').open('x') as f:json.dump(result,f,indent=2)
print('two session',result['status'],result.get('exit_code'),result.get('stderr','')[:200],flush=True)
