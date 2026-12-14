import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]

class CaptureTest(unittest.TestCase):
    def test_opt_in_and_binary_preservation(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / 'probe.cpp'
            binary = Path(tmp) / 'probe'
            source.write_text('''#include "backend/platform/cuda/qwen35_diagnostic_capture.h"\n#include <vector>\nint main(){neurx::cuda::hybrid::DiagnosticCapture d; d.write("sample", std::vector<float>{1.0f,-2.0f}, {1,2});}\n''')
            subprocess.run(['g++','-std=c++17','-I',str(ROOT),str(source),'-o',str(binary)],check=True)
            env = os.environ.copy(); env.pop('NEURX_QWEN35_CAPTURE_DIR',None)
            subprocess.run([str(binary)],cwd=tmp,env=env,check=True)
            self.assertEqual(sorted(p.name for p in Path(tmp).iterdir()), ['probe','probe.cpp'])
            out=Path(tmp)/'capture'; out.mkdir(); env['NEURX_QWEN35_CAPTURE_DIR']=str(out)
            subprocess.run([str(binary)],cwd=tmp,env=env,check=True)
            import json, struct
            self.assertEqual(struct.unpack('<2f',(out/'sample.f32').read_bytes()),(1.,-2.))
            self.assertEqual(json.loads((out/'sample.json').read_text()),{'shape':[1,2],'dtype':'float32'})
            repeated = subprocess.run([str(binary)],cwd=tmp,env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
            self.assertNotEqual(repeated.returncode,0)
            self.assertEqual(struct.unpack('<2f',(out/'sample.f32').read_bytes()),(1.,-2.))
