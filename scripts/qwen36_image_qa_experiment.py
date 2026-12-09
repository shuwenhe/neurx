#!/usr/bin/env python3
"""Run fixed native image-QA fixtures; save all answers and failures."""
import hashlib,json,os,pathlib,subprocess,sys,time
root=pathlib.Path(__file__).resolve().parents[1];out=pathlib.Path('/tmp/neurx_native_multimodal_phase2');model='/app/shuwen/model/Qwen3.6-35B-A3B';binary=out/'qwen35_vision_chat'
cases=[('green',out/'green.png','What is the dominant color in this image? Answer with one word.','green',8),('blue',out/'blue.png','What is the dominant color in this image? Answer with one word.','blue',8),('circle',out/'circle.png','What is the main black shape in this image? Answer with one word.','circle',8),('square',out/'square.png','What is the main black shape in this image? Answer with one word.','square',8),('triangle',out/'triangle.png','What is the main black shape in this image? Answer with one word.','triangle',8),('text',root/'artifact/acceptance/qwen35_vision/text_card.jpg','Read the text in this image.','BLUE 42',16),('scene',pathlib.Path('/usr/share/backgrounds/Clouds_by_Tibor_Mokanszki.jpg'),'Describe the main objects in this image.',None,20)]
results=[]
for name,image,prompt,expected,tokens in cases:
 cmd=[sys.executable,str(root/'scripts/qwen35_image_chat.py'),str(image),'--model',model,'--max-new-tokens',str(tokens),'--max-pixels','65536','--binary',str(binary)]; start=time.monotonic();p=subprocess.Popen(cmd,cwd=root,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True);p.stdin.write(prompt+'\n');p.stdin.close();peak=0
 while p.poll() is None:
  q=subprocess.run(['nvidia-smi','--query-compute-apps=pid,used_gpu_memory','--format=csv,noheader,nounits'],capture_output=True,text=True)
  for line in q.stdout.splitlines():
   try:
    pid,mem=[int(x.strip()) for x in line.split(',')];cl=pathlib.Path('/proc')/str(pid)/'cmdline'
    if cl.exists() and str(binary).encode() in cl.read_bytes():peak=max(peak,mem)
   except (ValueError,OSError):pass
  time.sleep(.5)
 stdout=p.stdout.read();stderr=p.stderr.read();(out/f'qa_{name}.stdout').write_text(stdout);(out/f'qa_{name}.stderr').write_text(stderr);actual=stdout.strip();ok=(expected.lower() in actual.lower()) if expected else None
 item={'case':name,'image':str(image),'image_sha256':hashlib.sha256(image.read_bytes()).hexdigest(),'prompt':prompt,'expected':expected,'output':actual,'semantic_match':ok,'exit_code':p.returncode,'process_gpu_sampled_peak_mib':peak,'wall_s':time.monotonic()-start,'stderr':stderr};results.append(item);(out/'qa_batch.json').write_text(json.dumps(results,indent=2)+'\n');print(name,'exit',p.returncode,'answer',repr(actual),'semantic_match',ok,'sampled_gpu_mib',peak,flush=True)
