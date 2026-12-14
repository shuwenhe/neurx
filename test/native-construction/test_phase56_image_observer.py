from pathlib import Path
import subprocess,tempfile,unittest
from PIL import Image
ROOT=Path(__file__).resolve().parents[2]
class ImageObserverTest(unittest.TestCase):
 def test_resize_observer_receives_actual_pixels_and_sizes(self):
  with tempfile.TemporaryDirectory() as d:
   d=Path(d);img=d/'image.png';Image.new('RGB',(64,32),(20,40,60)).save(img)
   source=d/'probe.cpp';source.write_text('''#include "src/runtime/model/qwen35_native_image.h"\n#include <iostream>\nint main(int argc,char**argv){auto c=neurx::runtime::model::read_image_config(argv[1]);auto out=neurx::runtime::model::preprocess_image_file(argv[2],c,[](int ow,int oh,int w,int h,const std::vector<float>& x){std::cout<<ow<<" "<<oh<<" "<<w<<" "<<h<<" "<<x.size()<<" "<<x[0]<<"\\n";});}\n''')
   binary=d/'probe';subprocess.run(['g++','-std=c++17','-O2','-I'+str(ROOT),str(source),str(ROOT/'src/runtime/model/qwen35_native_image.cpp'),'-lpng','-ljpeg','-o',str(binary)],check=True)
   proc=subprocess.run([str(binary),'/app/shuwen/model/Qwen3.6-35B-A3B',str(img)],check=True,text=True,capture_output=True)
   parts=proc.stdout.split();self.assertEqual(parts[:2],['64','32']); w,h=int(parts[2]),int(parts[3]);self.assertEqual(int(parts[4]),w*h*3);self.assertEqual(float(parts[5]),20.)
