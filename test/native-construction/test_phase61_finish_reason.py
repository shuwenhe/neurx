"""GPU integration checks for explicit EOS and token-limit finish reasons."""
import os
from pathlib import Path
import subprocess
import unittest

ROOT=Path(__file__).resolve().parents[2]
@unittest.skipUnless(os.environ.get('NEURX_PHASE61_BINARY'),'requires explicit GPU test binary')
class FinishReasonTest(unittest.TestCase):
    def run_case(self,limit):
        binary=Path(os.environ['NEURX_PHASE61_BINARY']); model=os.environ.get('CHAT_MODEL_PATH','/app/shuwen/model/Qwen3.6-35B-A3B')
        image=ROOT/'artifact/acceptance/qwen35_vision/red_card.jpg'
        return subprocess.run([str(binary),'--native-image',model,str(image),str(limit),'65536'],input='What is the dominant color? Answer with one word.\n',capture_output=True,text=True,errors='replace',timeout=900)
    def test_token_limit_is_truncated(self):
        result=self.run_case(1);self.assertEqual(result.returncode,0,result.stderr);self.assertIn('finish_reason=truncated',result.stderr)
    def test_observed_eos_is_reported(self):
        result=self.run_case(4);self.assertEqual(result.returncode,0,result.stderr);self.assertIn('finish_reason=eos',result.stderr)
if __name__=='__main__':unittest.main()
