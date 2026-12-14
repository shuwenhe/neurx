from pathlib import Path
from PIL import Image,ImageDraw,ImageFont
import json,hashlib
p=Path(__file__).resolve().parent;d=p/'ocr_cases';d.mkdir(exist_ok=True)
font='/usr/share/fonts/opentype/noto/NotoSansCJK-Medium.ttc'
cases=[('eng_png','HELLO',(480,180),54,'white','black','PNG'),('eng_jpg','WORLD',(640,240),58,'white','black','JPEG'),('digits_png','12345',(400,160),54,'white','black','PNG'),('digits_jpg','67890',(600,200),50,'#f1edcd','#171717','JPEG'),('zh_png','你好',(480,200),64,'white','black','PNG'),('zh_jpg','世界',(640,240),68,'white','black','JPEG'),('eng_blue','BLUE',(800,320),70,'#cfe2ff','#00245c','PNG'),('eng_yellow','STOP',(480,160),48,'#fff19c','#542000','JPEG'),('low_contrast','TEST',(640,240),52,'#bbbbbb','#777777','PNG'),('zh_dark','中文',(800,320),68,'#202020','#eeeeee','JPEG')]
rows=[]
for name,text,size,fs,bg,fg,fmt in cases:
 im=Image.new('RGB',size,bg);draw=ImageDraw.Draw(im);ft=ImageFont.truetype(font,fs);box=draw.textbbox((0,0),text,font=ft);xy=((size[0]-(box[2]-box[0]))//2-box[0],(size[1]-(box[3]-box[1]))//2-box[1]);draw.text(xy,text,font=ft,fill=fg);f=d/(name+('.jpg' if fmt=='JPEG' else '.png'));im.save(f,format=fmt,quality=95);rows.append(dict(case=name,expected=text,path=str(f),sha256=hashlib.sha256(f.read_bytes()).hexdigest(),size=size,font=font,font_size=fs,background=bg,foreground=fg,format=fmt))
(d/'manifest.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2)+'\n')
