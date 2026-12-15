"""Compare native resized RGB bytes with the installed Pillow reference."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
MODEL = Path(os.environ.get('CHAT_MODEL_PATH', '/app/shuwen/model/Qwen3.6-35B-A3B'))

class ResizeReferenceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix='neurx_resize_reference_')
        cls.work = Path(cls.tmp.name)
        cls.probe = cls.work / 'probe'
        subprocess.run(['c++', '-std=c++17', '-O2', str(ROOT / 'artifact/acceptance/phase6_continuation/preprocess/resize_probe.cpp'), str(ROOT / 'src/runtime/model/qwen35_native_image.cpp'), '-lpng', '-ljpeg', '-o', str(cls.probe)], check=True)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def compare(self, image):
        raw = self.work / 'pixels.bin'
        run = subprocess.run([str(self.probe), str(MODEL), str(image), str(raw)], capture_output=True, text=True, check=True)
        _, _, w, h = map(int, run.stdout.split())
        native = np.fromfile(raw, np.float32).reshape(h, w, 3)
        expected = np.asarray(Image.open(image).convert('RGB').resize((w, h), Image.Resampling.BICUBIC))
        count = int(np.count_nonzero(native != expected))
        self.assertEqual(count, 0, f'{image}: {count} differing RGB channels')

    def test_known_red_jpeg(self):
        self.compare(ROOT / 'artifact/acceptance/qwen35_vision/red_card.jpg')

    def test_known_ocr_jpeg(self):
        self.compare(ROOT / 'artifact/acceptance/qwen35_vision/text_card.jpg')

    def test_real_photo_when_available(self):
        photo = ROOT / 'artifact/acceptance/phase5_6/qa/photos/cat.jpg'
        if not photo.exists(): self.skipTest('local photograph fixture unavailable')
        self.compare(photo)

    def test_synthetic_patterns(self):
        for name, width, height in [('gradient', 351, 259), ('checker', 513, 287), ('pulse', 73, 99), ('solid', 300, 500), ('identity_axis', 256, 320), ('gradient', 67, 71), ('checker', 997, 121)]:
            y, x = np.indices((height, width))
            if name == 'gradient': a = np.stack((x % 256, y % 256, (x + y) % 256), axis=-1).astype(np.uint8)
            elif name == 'checker': a = np.repeat(((x + y) % 2 * 255).astype(np.uint8)[..., None], 3, axis=-1)
            elif name == 'pulse':
                a = np.zeros((height, width, 3), np.uint8); a[height // 2, width // 2] = (255, 127, 65)
            else: a = np.full((height, width, 3), (101, 42, 229), np.uint8)
            path = self.work / f'{name}.png'; Image.fromarray(a).save(path)
            with self.subTest(name=name): self.compare(path)

if __name__ == '__main__': unittest.main()
