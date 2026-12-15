"""GPU CLI check for help and exit control commands."""
import os
import json
from pathlib import Path
import subprocess
import unittest

ROOT=Path(__file__).resolve().parents[2]
@unittest.skipUnless(os.environ.get('NEURX_PHASE61_BINARY'),'requires explicit GPU test binary')
class ChatCommandsTest(unittest.TestCase):
    def test_help_and_exit_are_not_prompts(self):
        binary=Path(os.environ['NEURX_PHASE61_BINARY']); model=os.environ.get('CHAT_MODEL_PATH','/app/shuwen/model/Qwen3.6-35B-A3B')
        image=ROOT/'artifact/acceptance/qwen35_vision/red_card.jpg'
        run=subprocess.run([str(binary),'--native-image',model,str(image),'4','65536'],input='/help\n/exit\nThis line must not run.\n',capture_output=True,text=True,errors="replace",timeout=900)
        self.assertEqual(run.returncode,0,run.stderr)
        self.assertIn('Available commands:',run.stderr)
        self.assertEqual(run.stdout,'')
        self.assertNotIn('prompt_tokens=',run.stderr)
    def test_status_is_observational(self):
        binary=Path(os.environ['NEURX_PHASE61_BINARY']); model=os.environ.get('CHAT_MODEL_PATH','/app/shuwen/model/Qwen3.6-35B-A3B')
        image=ROOT/'artifact/acceptance/qwen35_vision/red_card.jpg'
        run=subprocess.run([str(binary),'--native-image',model,str(image),'4','65536'],input='/status\n/status --json\n/exit\n',capture_output=True,text=True,errors='replace',timeout=900)
        self.assertEqual(run.returncode,0,run.stderr)
        views=[json.loads(line) for line in run.stdout.splitlines()]
        self.assertEqual(len(views),2)
        for key in ('session_id','session_generation','request_id','vision_tokens','context_tokens','vision_encoder_calls'):
            self.assertEqual(views[0][key],views[1][key])
        self.assertEqual(views[0]['vision_encoder_calls'],1)
        self.assertTrue(views[0]['model_loaded']);self.assertGreater(views[0]['vision_tokens'],0)
        self.assertNotIn('prompt_tokens=',run.stderr)
if __name__=='__main__':unittest.main()
