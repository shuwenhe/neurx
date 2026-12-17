import json,os,pathlib,socket,subprocess
p=pathlib.Path(__file__).parent;results=[]
for name,closed in [('controller_open',False),('controller_disconnected',True)]:
 a,b=socket.socketpair(socket.AF_UNIX,socket.SOCK_SEQPACKET);env=os.environ.copy();env['NEURX_TEST_EVENT_FD']=str(b.fileno())
 if closed:a.close()
 proc=subprocess.run(['/tmp/neurx-phase411-native'],env=env,pass_fds=(b.fileno(),),capture_output=True,text=True);b.close();received=0
 if not closed:
  while a.recv(1024):received+=1
  a.close()
 expected='generated=4 sent=0 rejected=4' if closed else 'generated=4 sent=4 rejected=0';ok=proc.returncode==0 and expected in proc.stdout and (closed or received==4);results.append({'scenario':name,'status':'PASS' if ok else 'FAIL','stdout':proc.stdout,'stderr':proc.stderr,'exit_code':proc.returncode,'records_received':received})
out={'status':'PASS' if all(x['status']=='PASS' for x in results) else 'FAIL','command':['python3',str(p/'native_counter_controller.py')],'scope':'native scheduler host process; counters are socket send results, not durable persistence or ACK','cases':results};(p/'02_native_generation_counters.json').write_text(json.dumps(out,indent=2)+'\n');print(out['status'],results)
