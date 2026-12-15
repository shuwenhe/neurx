"""Rebuild the pre-fix native resize trace in a new empty output directory."""
import argparse
import os
from pathlib import Path
import subprocess
import tempfile

root=Path(__file__).resolve().parents[5]
parser=argparse.ArgumentParser();parser.add_argument('output',type=Path);args=parser.parse_args()
args.output.mkdir(parents=True,exist_ok=False)
s=subprocess.check_output(['git','show','ee879882:src/runtime/model/qwen35_native_image.cpp'],cwd=root,text=True)
s=s.replace('#include <cstdio>','#include <cstdio>\n#include <iostream>\n#include <iomanip>\n#include <cstdlib>')
s=s.replace('auto xaxis=make_axis(in.w,w),yaxis=make_axis(in.h,h);std::vector<unsigned char> tmp','auto xaxis=make_axis(in.w,w),yaxis=make_axis(in.h,h); int tx=std::atoi(std::getenv("TRACE_X")),ty=std::atoi(std::getenv("TRACE_Y")),tc=std::atoi(std::getenv("TRACE_C"));std::cerr<<std::setprecision(17);std::vector<unsigned char> tmp')
old='tmp[(size_t(y)*w+xx)*3+c]=round_pixel(v);'
new='if(xx==tx&&c==tc&&y>=yaxis.xmin[ty]&&y<yaxis.xmin[ty]+yaxis.xmax[ty]){std::cerr<<"H y="<<y<<" accum="<<v<<" rounded="<<int(round_pixel(v))<<" terms=";for(int i=0;i<xaxis.xmax[xx];++i)std::cerr<<int(in.rgb[(size_t(y)*in.w+xaxis.xmin[xx]+i)*3+c])<<":"<<xaxis.weights[xx][i]<<",";std::cerr<<"\\n";}tmp[(size_t(y)*w+xx)*3+c]=round_pixel(v);'
assert old in s;s=s.replace(old,new)
old='out.rgb[(size_t(yy)*w+x)*3+c]=float(round_pixel(v));'
new='if(yy==ty&&x==tx&&c==tc){std::cerr<<"V accum="<<v<<" rounded="<<int(round_pixel(v))<<" terms=";for(int i=0;i<yaxis.xmax[yy];++i)std::cerr<<int(tmp[(size_t(yaxis.xmin[yy]+i)*w+x)*3+c])<<":"<<yaxis.weights[yy][i]<<",";std::cerr<<"\\n";}out.rgb[(size_t(yy)*w+x)*3+c]=float(round_pixel(v));'
assert old in s;s=s.replace(old,new)
cases=[('red','artifact/acceptance/qwen35_vision/red_card.jpg',58,33,1),('digits','artifact/acceptance/phase5_6_1/ocr_cases/digits_png.png',267,83,0),('zh','artifact/acceptance/phase5_6_1/ocr_cases/zh_jpg.jpg',206,76,0)]
with tempfile.TemporaryDirectory(prefix='neurx_old_resize_') as td:
 p=Path(td);source=p/'old_image.cpp';source.write_text(s);binary=p/'probe'
 subprocess.run(['c++','-std=c++17','-O2','-I',str(root/'src/runtime/model'),str(root/'artifact/acceptance/phase6_continuation/preprocess/resize_probe.cpp'),str(source),'-lpng','-ljpeg','-o',str(binary)],check=True)
 for name,image,x,y,c in cases:
  env=os.environ.copy();env.update(TRACE_X=str(x),TRACE_Y=str(y),TRACE_C=str(c))
  r=subprocess.run([str(binary),'/app/shuwen/model/Qwen3.6-35B-A3B',str(root/image),str(p/(name+'.bin'))],capture_output=True,text=True,check=True,env=env)
  (args.output/(name+'.stdout')).write_text(r.stdout);(args.output/(name+'.trace')).write_text(r.stderr)
