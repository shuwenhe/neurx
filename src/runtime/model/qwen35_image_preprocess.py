"""Prepare a single Qwen3.5 MoE image for its vision patch embedding.

This module only prepares input data; it does not execute the vision encoder.
"""
import math

import numpy as np
from PIL import Image


def preprocess_image(image: Image.Image, *, min_pixels: int = 65536,
                     max_pixels: int = 16777216) -> tuple[np.ndarray, tuple[int, int, int]]:
    """Return float32 flattened 16x16 patches and the (time, height, width) grid.

    Values and patch order follow the checkpoint's Qwen2-VL image processor:
    RGB, bicubic resize, [-1, 1] normalization, duplicated temporal frames,
    and spatial groups of 2x2 adjacent patches.
    """
    if not isinstance(image, Image.Image):
        raise TypeError('image must be a PIL image')
    height, width = image.height, image.width
    if min(height, width) <= 0 or max(height, width) / min(height, width) > 200:
        raise ValueError('invalid image dimensions or aspect ratio exceeds 200')
    if min_pixels <= 0 or max_pixels < min_pixels:
        raise ValueError('invalid pixel bounds')
    factor = 32
    h = round(height / factor) * factor
    w = round(width / factor) * factor
    if h * w > max_pixels:
        scale = math.sqrt(height * width / max_pixels)
        h = max(factor, math.floor(height / scale / factor) * factor)
        w = max(factor, math.floor(width / scale / factor) * factor)
    elif h * w < min_pixels:
        scale = math.sqrt(min_pixels / (height * width))
        h = math.ceil(height * scale / factor) * factor
        w = math.ceil(width * scale / factor) * factor
    if h <= 0 or w <= 0:
        raise ValueError('resized image dimensions must be positive')
    rgb = image.convert('RGB').resize((w, h), Image.Resampling.BICUBIC)
    pixels = np.asarray(rgb, dtype=np.float32).transpose(2, 0, 1) / np.float32(255.0)
    pixels = (pixels - np.float32(0.5)) / np.float32(0.5)
    gh, gw = h // 16, w // 16
    patches = pixels.reshape(3, gh // 2, 2, 16, gw // 2, 2, 16)
    patches = patches.transpose(1, 4, 2, 5, 0, 3, 6)
    patches = np.repeat(patches[..., None, :, :], 2, axis=5)
    return patches.reshape(gh * gw, 3 * 2 * 16 * 16), (1, gh, gw)
