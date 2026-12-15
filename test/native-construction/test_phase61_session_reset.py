"""GPU integration check: /reset clears the image and starts a text session."""
import os
import re
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[2]
@unittest.skipUnless(os.environ.get('NEURX_PHASE61_BINARY'), 'requires explicit GPU test binary')
class SessionResetTest(unittest.TestCase):
    def test_reset_then_text(self):
        binary=Path(os.environ['NEURX_PHASE61_BINARY'])
        model=os.environ.get('CHAT_MODEL_PATH','/app/shuwen/model/Qwen3.6-35B-A3B')
        image=ROOT/'artifact/acceptance/qwen35_vision/red_card.jpg'
        run=subprocess.run([str(binary),'--native-image',model,str(image),'4','65536'],input='/reset\nWhat is 2+2? Answer with one number.\n',text=True,capture_output=True,timeout=900)
        self.assertEqual(run.returncode,0,run.stderr)
        self.assertIn('session_reset',run.stderr)
        self.assertEqual(run.stdout.strip(),'4')

    def test_image_then_reset_matches_fresh_text(self):
        binary=Path(os.environ['NEURX_PHASE61_BINARY'])
        model=os.environ.get('CHAT_MODEL_PATH','/app/shuwen/model/Qwen3.6-35B-A3B')
        image=ROOT/'artifact/acceptance/qwen35_vision/red_card.jpg'
        command=[str(binary),'--native-image',model,str(image),'4','65536']
        prompt='What is 2+2? Answer with one number.\n'
        fresh=subprocess.run(command,input='/reset\n'+prompt,text=True,capture_output=True,timeout=900)
        reused=subprocess.run(command,input='What is the dominant color? Answer with one word.\n/reset\n'+prompt,text=True,capture_output=True,timeout=900)
        self.assertEqual(fresh.returncode,0,fresh.stderr)
        self.assertEqual(reused.returncode,0,reused.stderr)
        self.assertIn('session_reset',reused.stderr)
        self.assertEqual(fresh.stdout.strip(),'4')
        self.assertEqual(reused.stdout.splitlines()[-1].strip(),fresh.stdout.strip())
        times=re.findall(r'cpp_first_token_s=([0-9.]+).*?ttft_s=([0-9.]+)',reused.stderr)
        self.assertEqual(len(times),2,reused.stderr)
        self.assertAlmostEqual(float(times[1][0]),float(times[1][1]),places=4)
    def test_reset_with_capture_does_not_overwrite(self):
        binary=Path(os.environ['NEURX_PHASE61_BINARY'])
        model=os.environ.get('CHAT_MODEL_PATH','/app/shuwen/model/Qwen3.6-35B-A3B')
        image=ROOT/'artifact/acceptance/qwen35_vision/red_card.jpg'
        with tempfile.TemporaryDirectory(prefix='neurx_reset_capture_') as directory:
            env=os.environ.copy(); env['NEURX_QWEN35_CAPTURE_DIR']=directory
            run=subprocess.run([str(binary),'--native-image',model,str(image),'4','65536'],input='What is the dominant color? Answer with one word.\n/reset\nWhat is 2+2? Answer with one number.\n',text=True,capture_output=True,timeout=900,env=env)
            self.assertEqual(run.returncode,0,run.stderr)
            self.assertIn('capture_disabled_after_reset',run.stderr)
            self.assertTrue((Path(directory)/'first_token_logits.f32').is_file())
            self.assertEqual(run.stdout.splitlines()[-1].strip(),'4')
if __name__=='__main__': unittest.main()
