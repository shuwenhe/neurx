import subprocess,time,pathlib,json,hashlib,os
p=pathlib.Path('/tmp/neurx_native_multimodal_phase4');b=p/'qwen35_vision_chat';model='/app/shuwen/model/Qwen3.6-35B-A3B';cases=[('red','/tmp/neurx_native_multimodal_phase2/red.png','What is the dominant color in this image? Answer with one word.',4,'65536'),('blue','/tmp/neurx_native_multimodal_phase2/blue.png','What is the dominant color in this image? Answer with one word.',4,'65536'),('ocr','/app/shuwen/neurx/artifact/acceptance/qwen35_vision/text_card.jpg','Read the text in this image.',8,'65536'),('scene','/usr/share/backgrounds/Clouds_by_Tibor_Mokanszki.jpg','Describe the main objects in this image.',20,'65536'),('default_ocr','/app/shuwen/neurx/artifact/acceptance/qwen35_vision/text_card.jpg','Read the text in this image.',8,None)]
result=[]
for name,img,prompt,tokens,cap in cases:
 cmd=[str(b),'--native-image',model,img,str(tokens)]+([cap] if cap else []);start=time.monotonic()
 with (p/(name+'.out')).open('w') as o,(p/(name+'.err')).open('w') as e:
  proc=subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=o,stderr=e,text=True,env={'PATH':'/nonexistent','LC_ALL':'C'});proc.stdin.write(prompt+'\n');proc.stdin.close();peak=0
  while proc.poll() is None:
   q=subprocess.run(['/usr/bin/nvidia-smi','--query-compute-apps=pid,used_gpu_memory','--format=csv,noheader,nounits'],capture_output=True,text=True)
   for line in q.stdout.splitlines():
    try:
     pid,mem=map(int,line.split(','));peak=max(peak,mem) if pid==proc.pid else peak
    except ValueError:pass
   time.sleep(.5)
 row={'case':name,'command':cmd,'image_sha256':hashlib.sha256(pathlib.Path(img).read_bytes()).hexdigest(),'prompt':prompt,'exit':proc.returncode,'output':(p/(name+'.out')).read_text().strip(),'stderr':(p/(name+'.err')).read_text(),'sampled_peak_mib':peak,'wall_s':time.monotonic()-start};result.append(row);(p/'native_qa.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(row),flush=True)
