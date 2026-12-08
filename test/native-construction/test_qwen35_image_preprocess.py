import importlib.util
import pathlib
import unittest

import numpy as np
from PIL import Image

MODULE = pathlib.Path(__file__).resolve().parents[2] / 'src/runtime/model/qwen35_image_preprocess.py'
spec = importlib.util.spec_from_file_location('qwen35_image_preprocess', MODULE)
processor = importlib.util.module_from_spec(spec)
spec.loader.exec_module(processor)


class ImagePreprocessTest(unittest.TestCase):
    def test_black_rgb_image_has_expected_grid_and_normalization(self):
        pixels, grid = processor.preprocess_image(Image.new('RGB', (256, 256), 'black'))
        self.assertEqual(grid, (1, 16, 16))
        self.assertEqual(pixels.shape, (256, 1536))
        np.testing.assert_array_equal(pixels, -1.0)

    def test_patch_order_temporal_duplication_and_channels(self):
        image = np.zeros((256, 256, 3), dtype=np.uint8)
        image[0:16, 0:16] = [255, 0, 128]
        image[0:16, 16:32] = [0, 255, 0]
        image[16:32, 0:16] = [0, 0, 255]
        pixels, _ = processor.preprocess_image(Image.fromarray(image))
        self.assertEqual(float(pixels[0, 0]), 1.0)
        self.assertEqual(float(pixels[0, 256]), 1.0)
        self.assertEqual(float(pixels[0, 512]), -1.0)
        self.assertAlmostEqual(float(pixels[0, 1024]), 2 * 128 / 255 - 1, places=6)
        self.assertEqual(float(pixels[1, 512]), 1.0)
        self.assertEqual(float(pixels[2, 1024]), 1.0)

    def test_extreme_aspect_ratio_rejected(self):
        with self.assertRaisesRegex(ValueError, 'aspect ratio'):
            processor.preprocess_image(Image.new('RGB', (1, 201)))


if __name__ == '__main__':
    unittest.main()
