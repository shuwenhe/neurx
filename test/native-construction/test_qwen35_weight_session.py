import subprocess
import tempfile
import unittest
from pathlib import Path
from test_qwen35_stage1 import model_fixture
ROOT=Path(__file__).resolve().parents[2]
class WeightSessionTest(unittest.TestCase):
    def test_bounded_bf16_cache_and_concurrent_views(self):
        with tempfile.TemporaryDirectory(prefix='neurx-session-') as d:
            p=Path(d); model_fixture(p)
            cmd=['nvcc','-std=c++17','-O2','-U_FORTIFY_SOURCE','-D_FORTIFY_SOURCE=0','-arch=sm_89','-Xcompiler=-pthread',str(ROOT/'test/native-construction/qwen35_weight_session_probe.cu'),str(ROOT/'backend/platform/cuda/qwen35_weight_session.cu'),*[str(ROOT/'src/runtime/model'/n) for n in ('hybrid_config.cpp','mapped_weight_store.cpp','architecture_registry.cpp','qwen35_checkpoint_binding.cpp')],'-lcrypto','-o',str(p/'probe')]
            subprocess.run(cmd,check=True,capture_output=True,text=True)
            result=subprocess.run([str(p/'probe'),str(p)],check=True,capture_output=True,text=True)
            self.assertEqual(result.stdout.strip(),'PASS 16 1 2')
            real=Path('/app/shuwen/model/Qwen3.6-35B-A3B')
            if real.is_dir():
                result=subprocess.run([str(p/'probe'),str(real),'real'],check=True,capture_output=True,text=True)
                self.assertEqual(result.stdout.strip(),'REAL 4194304 2097152 6291456 6291456')
