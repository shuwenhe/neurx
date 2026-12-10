import subprocess, time, json, threading, os
from pathlib import Path
from PIL import Image
ROOT=Path('/app/shuwen/neurx')
BINARY=ROOT/'artifact/build/qwen35_native/qwen35_vision_chat'
MODEL='/app/shuwen/model/Qwen3.6-35B-A3B'
BASE=Path('/tmp/qwen36_phase51')
PROMPT_COLOR='What is the dominant color in this image? Answer with one word.'
PROMPT_OCR='Read the text exactly as shown in the image.'
ocr_expected={
'ocr_1_BLUE_42.png':'BLUE 42','ocr_2_HELLO_WORLD.png':'HELLO WORLD','ocr_3_123456.png':'123456','ocr_4_NEURX_AI.png':'NEURX AI','ocr_5_QWEN_3.6.png':'QWEN 3.6'}
cases=[]
for p in sorted(BASE.glob('color_*.png')):
    cases.append({'kind':'color','image':str(p),'prompt':PROMPT_COLOR,'expected':p.stem.split('_',1)[1]})
for p in sorted(BASE.glob('ocr_*.png')):
    cases.append({'kind':'ocr','image':str(p),'prompt':PROMPT_OCR,'expected':ocr_expected[p.name]})
photo_prompts={
'cat':'Describe the main animal in this photo and state how many animals are visible.',
'dog':'Describe the main animal in this photo and state how many animals are visible.',
'car':'Describe the main vehicle in this photo and state how many vehicles are visible.',
'fruit':'Describe the fruits in this photo and state what scene is shown.',
'interior':'Describe the indoor environment shown in this photo.',
'outdoor':'Describe the outdoor scene shown in this photo.'}
for p in sorted((BASE/'photos').glob('*')):
    cases.append({'kind':'photo','image':str(p),'prompt':photo_prompts[p.stem],'expected':p.stem})

def normalized(s):
    import re
    return re.sub(r'[^A-Za-z0-9]+',' ',s.upper()).strip()

def cer(ref, hyp):
    import difflib
    r=normalized(ref).replace(' ','') if ref else ''
    h=normalized(hyp).replace(' ','')
    sm=difflib.SequenceMatcher(None,r,h)
    return 1-sm.ratio() if r else (0 if not h else 1)

results=[]
for c in cases:
    im=Image.open(c['image'])
    res=None
    peak={'memory_mib':0,'util_pct':0}
    def poll():
        while res is None:
            try:
                out=subprocess.check_output(['nvidia-smi','--query-gpu=memory.used,utilization.gpu','--format=csv,noheader,nounits'],text=True).strip().split(',')
                peak['memory_mib']=max(peak['memory_mib'],int(out[0].strip()))
                peak['util_pct']=max(peak['util_pct'],int(out[1].strip()))
            except Exception:
                pass
            time.sleep(.5)
    t=threading.Thread(target=poll,daemon=True); t.start()
    begin=time.monotonic()
    proc=subprocess.run(['python3','scripts/qwen35_image_chat.py',c['image'],'--model',MODEL,'--max-new-tokens','32','--max-pixels','65536','--binary',str(BINARY)],cwd=ROOT,input=c['prompt']+'\n',text=True,capture_output=True)
    wall=time.monotonic()-begin
    res=proc
    cjson={'kind':c['kind'],'image':c['image'],'resolution':[im.width,im.height],'prompt':c['prompt'],'expected':c['expected'],'exit_code':proc.returncode,'wall_s':wall,'stdout':proc.stdout.strip(),'stderr':proc.stderr.strip(),'peak_sampled_memory_mib':peak['memory_mib'],'peak_sampled_util_pct':peak['util_pct']}
    if c['kind']=='ocr':
        exact=(proc.stdout.strip()==c['expected'])
        norm=(normalized(proc.stdout.strip())==normalized(c['expected']))
        cjson.update({'exact_match':exact,'normalized_match':norm,'character_error_rate':cer(c['expected'],proc.stdout.strip())})
    results.append(cjson)
    (BASE/'phase51_results.json').write_text(json.dumps(results,indent=2)+'\n')
    print(json.dumps(cjson,ensure_ascii=False),flush=True)
print(json.dumps({'completed':len(results),'output':str(BASE/'phase51_results.json')},indent=2))
