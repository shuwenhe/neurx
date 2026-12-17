import concurrent.futures, sys, threading
sys.path.insert(0,'/tmp/neurx-acceptance-openai')
import openai

def run(base,key):
 client=openai.OpenAI(api_key=key,base_url=base,max_retries=0,timeout=300)
 results={'sdk_version':openai.__version__,'base_url':base}
 def capture(name,fn):
  try:results[name]={'result':fn()}
  except Exception as e:results[name]={'error_type':type(e).__name__,'status_code':getattr(e,'status_code',None)}
 def generate(prompt='What is 2 + 3? Answer with the number only.'):
  return client.chat.completions.create(model='Qwen3.6-35B-A3B',messages=[{'role':'user','content':prompt}],temperature=0,max_tokens=5).model_dump()
 capture('models',lambda:client.models.list().model_dump())
 capture('completion',generate)
 def stream():
  return [x.model_dump() for x in client.chat.completions.create(model='Qwen3.6-35B-A3B',messages=[{'role':'user','content':'What is 3 + 4? Answer with the number only.'}],temperature=0,max_tokens=5,stream=True)]
 capture('stream',stream)
 def invalid():
  try:client.chat.completions.create(model='Qwen3.6-35B-A3B',messages=[{'role':'user','content':'Hello'}],temperature=.7,max_tokens=2)
  except openai.APIStatusError as e:return {'status_code':e.status_code,'body':e.body}
  return {'unexpected_success':True}
 capture('invalid_temperature',invalid)
 def bad_auth():
  c=openai.OpenAI(api_key='invalid-test-key',base_url=base,max_retries=0,timeout=10)
  try:c.models.list()
  except openai.APIStatusError as e:return {'status_code':e.status_code}
  return {'unexpected_success':True}
 capture('bad_auth',bad_auth)
 barrier=threading.Barrier(2)
 def concurrent_call(i):
  barrier.wait()
  try:return {'result':generate('What is '+str(i)+' + 2? Answer with the number only.')}
  except Exception as e:return {'error_type':type(e).__name__,'status_code':getattr(e,'status_code',None)}
 with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:results['concurrent']=list(pool.map(concurrent_call,[1,2]))
 results['cancellation']='PENDING: SDK has no server-specific cancellation operation tested here'
 client.close();return results
