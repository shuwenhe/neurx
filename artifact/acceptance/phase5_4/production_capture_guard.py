import subprocess,os,time,sys,signal,fcntl
lock=open('/tmp/neurx_phase54_gpu.lock','w'); fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
def other():
    matches=[]
    for pid in os.listdir('/proc'):
        if not pid.isdigit() or int(pid)==os.getpid(): continue
        try:
            raw=open('/proc/'+pid+'/cmdline','rb').read().split(b'\0')
            exe=os.path.basename(raw[0].decode(errors='replace'))
            if exe.startswith(('qwen35_vision_chat','qwen35_vision_capture','qwen35_vision_cache8')): matches.append((pid,exe))
        except (OSError,IndexError): pass
    return matches
busy=other(); print('preflight_other_models=',busy,flush=True)
if busy: sys.exit(3)
f=open('/app/shuwen/neurx/artifact/acceptance/phase5_4/production_capture.stdout','w'); e=open('/app/shuwen/neurx/artifact/acceptance/phase5_4/production_capture.stderr','w')
p=subprocess.Popen(['/tmp/neurx_phase53/qwen35_vision_capture','--native-image','/app/shuwen/model/Qwen3.6-35B-A3B','/app/shuwen/neurx/artifact/acceptance/qwen35_vision/text_card.jpg','4','65536'],stdin=subprocess.PIPE,stdout=f,stderr=e,text=True)
p.stdin.write('Read the text exactly as shown in the image.\n');p.stdin.close()
while p.poll() is None:
    others=[x for x in other() if int(x[0])!=p.pid]
    if others:
        print('external model detected; stopping own process:',others,flush=True);p.terminate();p.wait();sys.exit(4)
    time.sleep(1)
print('capture_exit=',p.returncode,flush=True);sys.exit(p.returncode)
