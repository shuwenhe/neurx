"""GPU integration checks for image replacement and failure preservation."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
PROMPT = 'What is the dominant color in the image? Answer with one word.'

@unittest.skipUnless(os.environ.get('NEURX_PHASE61_BINARY'), 'requires explicit GPU test binary')
class ImageReplacementTest(unittest.TestCase):
    def setUp(self):
        self.binary = Path(os.environ['NEURX_PHASE61_BINARY'])
        self.model = os.environ.get('CHAT_MODEL_PATH', '/app/shuwen/model/Qwen3.6-35B-A3B')
        self.tmp = tempfile.TemporaryDirectory(prefix='neurx_replace_')
        self.red = Path(self.tmp.name) / 'red.png'
        self.blue = Path(self.tmp.name) / 'blue.png'
        Image.new('RGB', (256, 256), (255, 0, 0)).save(self.red)
        Image.new('RGB', (256, 256), (0, 0, 255)).save(self.blue)

    def tearDown(self):
        if hasattr(self, 'tmp'): self.tmp.cleanup()

    def run_chat(self, text):
        return subprocess.run([str(self.binary), '--native-image', self.model, str(self.red), '4', '65536'], input=text, text=True, capture_output=True, timeout=1200)

    def test_failed_image_preserves_active_session(self):
        missing = Path(self.tmp.name) / 'missing.png'
        run = self.run_chat(f'{PROMPT}\n/image {missing}\n{PROMPT}\n')
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn('image_load_error', run.stderr)
        self.assertEqual([x.strip().lower() for x in run.stdout.splitlines()], ['red', 'red'])

    def test_replacement_starts_new_image_session(self):
        run = self.run_chat(f'{PROMPT}\n/image {self.blue}\n{PROMPT}\n')
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn('image_replaced', run.stderr)
        self.assertEqual([x.strip().lower() for x in run.stdout.splitlines()], ['red', 'blue'])

if __name__ == '__main__': unittest.main()
