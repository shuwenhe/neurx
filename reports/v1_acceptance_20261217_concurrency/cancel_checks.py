import concurrent.futures, http.client, json, threading, time

def run(port,key,chat,request,metrics,wait_for):
 results={}
 with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
  pending=pool.submit(chat,'prefill-cancel');wait_for('neurx_active_requests',1)
  results['prefill_cancel_reply']=request('POST','/v1/requests/prefill-cancel/cancel');results['prefill_request']=pending.result()
  results['prefill_repeat_after_terminal']=request('POST','/v1/requests/prefill-cancel/cancel')
 done=chat('already-completed');results['completed_request']=done;results['cancel_after_completion']=request('POST','/v1/requests/already-completed/cancel')
 event=threading.Event()
 def stream():
  conn=http.client.HTTPConnection('127.0.0.1',port,timeout=180);body={'model':'Qwen3.6-35B-A3B','messages':[{'role':'user','content':'Count from one to thirty, separated by commas.'}],'max_tokens':50,'temperature':0,'stream':True};result={'chunks':[]}
  try:
   conn.request('POST','/v1/chat/completions',json.dumps(body),{'Authorization':'Bearer '+key,'Content-Type':'application/json','X-NeurX-Request-ID':'decode-cancel'});resp=conn.getresponse();result['status']=resp.status
   while True:
    line=resp.readline()
    if not line:break
    text=line.decode(errors='replace').strip()
    if text:result['chunks'].append(text)
    if text.startswith('data: ') and text!='data: [DONE]':
     try:
      obj=json.loads(text[6:]);delta=obj.get('choices',[{}])[0].get('delta',{})
      if delta.get('content'):event.set()
     except (ValueError,IndexError):pass
    if text=='data: [DONE]':break
  except Exception as e:result['error']=type(e).__name__+': '+str(e)
  finally:conn.close()
  return result
 with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
  future=pool.submit(stream)
  if event.wait(180):results['decode_cancel_reply']=request('POST','/v1/requests/decode-cancel/cancel')
  else:results['decode_cancel_reply']={'error':'no content within 180 seconds'}
  results['decode_stream']=future.result()
 results['metrics_after']=metrics();results['limitations']=['Prefill phase is inferred from immediate cancellation after active metric; verify service log for actual phase.','Client disconnect, cancellation/completion race, and GPU resource release are not established by these checks.']
 return results
