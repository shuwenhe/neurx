import json,pathlib,subprocess,time
R=pathlib.Path('/app/shuwen/neurx');O=pathlib.Path('/tmp/neurx_phase52_assets'); P=pathlib.Path('/tmp/qwen36_phase51/photos'); MODEL='/app/shuwen/model/Qwen3.6-35B-A3B'
cases=[('car',P/'car.jpg'),('cat',P/'cat.jpg'),('theater',P/'interior.jpg'),('outdoor',P/'outdoor.jpg'),('apple',O/'apple_fruit.jpg'),('artwork',P/'fruit.jpg')]
questions=['What is the main object and what does it look like? Answer briefly.','Describe the scene and where the main object is relative to its surroundings. Answer briefly.','How many main objects are visible? Answer briefly.']
for name,path in cases:
 out=O/('photo_'+name+'.json')
 if out.exists(): print('existing, skipping',out,flush=True);continue
 cmd=['python3','scripts/qwen35_image_chat.py',str(path),'--model',MODEL,'--max-pixels','65536','--max-new-tokens','64','--binary','artifact/build/qwen35_native/qwen35_vision_chat']
 start=time.monotonic();r=subprocess.run(cmd,cwd=R,input='\n'.join(questions)+'\n',text=True,capture_output=True)
 data={'image':str(path),'category':'artwork' if name=='artwork' else 'photograph','questions':questions,'raw_stdout':r.stdout,'stderr':r.stderr,'exit_code':r.returncode,'wall_s':time.monotonic()-start,'note':'Three turns share one image and a conversation; raw stdout retains model output and CLI framing.'}
 out.write_text(json.dumps(data,indent=2,ensure_ascii=False)+'\n');print(name,json.dumps(data,ensure_ascii=False),flush=True)
 if r.returncode: break
