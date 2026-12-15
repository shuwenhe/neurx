#!/usr/bin/env python3
"""Generate the incomplete, synthetic portion of Phase 6.1 semantic fixtures.

No inference or scoring is performed. Existing output directories are rejected.
"""
import argparse
import hashlib
import json
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, __version__ as pillow_version

COLORS=[('red',(255,0,0)),('green',(0,160,0)),('blue',(0,0,255)),('yellow',(255,255,0)),('black',(0,0,0)),('white',(255,255,255)),('orange',(255,128,0)),('purple',(128,0,128))]
TEXTS=['HELLO','WORLD','NEURX','QWEN','STOP','12345','67890','314159','20261215','987654','你好','世界','中文','北京','测试']
SIZES=[(64,1024),(1024,64),(97,503),(503,97),(127,383),(383,127),(191,319),(319,191),(257,257),(511,255)]

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def build(out: Path, font_path: Path):
    out=Path(out); font_path=Path(font_path)
    if out.exists(): raise FileExistsError(str(out))
    font=ImageFont.truetype(str(font_path),60)
    out.mkdir(parents=True)
    rows=[]
    def save(name,category,image,prompt,expected,normalization):
        path=out/(name+'.png'); image.save(path,format='PNG')
        rows.append({'id':name,'category':category,'image':path.name,'sha256':digest(path),'dimensions':list(image.size),'prompt':prompt,'expected':expected,'acceptable_answers':[expected],'normalization':normalization,'max_pixels':65536,'max_new_tokens':64,'decoding':'greedy'})
    for name,rgb in COLORS:
        save('color_'+name,'geometry',Image.new('RGB',(256,256),rgb),'What is the dominant color? Answer with one word.',name,'strip and casefold')
    for name in ('circle','square'):
        image=Image.new('RGB',(256,256),'white'); draw=ImageDraw.Draw(image)
        if name=='circle':draw.ellipse((58,58,198,198),fill='black')
        else:draw.rectangle((58,58,198,198),fill='black')
        save('shape_'+name,'geometry',image,'What is the black shape? Answer with one word.',name,'strip and casefold')
    for index,text in enumerate(TEXTS):
        image=Image.new('RGB',(512,192),'white');draw=ImageDraw.Draw(image);box=draw.textbbox((0,0),text,font=font);x=(512-(box[2]-box[0]))//2-box[0];y=(192-(box[3]-box[1]))//2-box[1];draw.text((x,y),text,font=font,fill='black')
        save(f'ocr_{index:02d}','ocr',image,'Read the text exactly as shown. Output only the text.',text,'strip and casefold; report exact match separately')
    for index,size in enumerate(SIZES):
        name,rgb=COLORS[index%len(COLORS)];save(f'size_{index:02d}','special_size',Image.new('RGB',size,rgb),'What is the dominant color? Answer with one word.',name,'strip and casefold')
    manifest={'status':'INCOMPLETE','missing_categories':{'real_objects':15,'complex_scenes':10},'pillow_version':pillow_version,'font_path':str(font_path),'font_sha256':digest(font_path),'scoring':'Exact raw output and normalized output must be reported separately; truncated generations are not complete successes.','samples':rows}
    (out/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
    return manifest

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('output',type=Path);parser.add_argument('--font',type=Path,default=Path('/usr/share/fonts/opentype/noto/NotoSansCJK-Medium.ttc'));args=parser.parse_args();build(args.output,args.font)
if __name__=='__main__':main()
