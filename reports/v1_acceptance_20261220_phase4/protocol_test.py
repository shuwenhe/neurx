import datetime,json,os,pathlib,select,socket,subprocess,time
P=pathlib.Path(__file__).parent;records=[]
def stamp():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def scenario(name,kind):
 a,b=socket.socketpair();a.settimeout(5);env=os.environ.copy();env.update(NEURX_TEST_BARRIER_FD=str(b.fileno()),NEURX_TEST_BARRIER_POINT='terminal',NEURX_TEST_BARRIER_ID='test');start=time.monotonic();events=[]
 p=subprocess.Popen(['/tmp/neurx-phase4-barrier-protocol','2' if kind=='repeat' else '1'],env=env,pass_fds=(b.fileno(),),stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,bufsize=1);b.close()
 try:
  for i in range(2 if kind=='repeat' else 1):
   line=p.stdout.readline().strip();events.append([stamp(),line]);assert line==f'before {i}'
   msg=a.recv(1);events.append([stamp(),'hit',msg.decode()]);assert msg==b'H'
   if kind=='release' or kind=='repeat':
    assert not select.select([p.stdout],[],[],.2)[0], 'worker did not pause';events.append([stamp(),'verified_paused']);a.sendall(b'R');events.append([stamp(),'release']);line=p.stdout.readline().strip();events.append([stamp(),line]);assert line==f'after {i}'
   elif kind=='disconnect':a.close();events.append([stamp(),'controller_disconnected'])
   elif kind=='timeout':events.append([stamp(),'awaiting_timeout'])
  out,err=p.communicate(timeout=66);events.append([stamp(),'exit',p.returncode]);assert p.returncode==0
  if kind in ('timeout','disconnect'):assert 'after 0' in out and 'timeout or controller disconnected' in err
  elapsed=time.monotonic()-start
  if kind=='timeout':assert 59<=elapsed<66,elapsed
  if kind=='disconnect':assert elapsed<5,elapsed
  records.append({'scenario':name,'status':'PASS','events':events,'elapsed_s':round(elapsed,3),'stdout_remaining':out,'stderr':err,'exit_code':p.returncode})
 except Exception as e:
  p.kill();out,err=p.communicate();records.append({'scenario':name,'status':'FAIL','error':repr(e),'events':events,'stderr':err})
 finally:a.close();(P/'02_barrier_protocol.json').write_text(json.dumps({'command':'python3 reports/v1_acceptance_20261220_phase4/protocol_test.py','cases':records},indent=2)+'\n')
for n,k in [('release','release'),('repeated_activation','repeat'),('parent_disconnect','disconnect'),('timeout_60s','timeout')]:scenario(n,k);print(n,records[-1]['status'],flush=True)
