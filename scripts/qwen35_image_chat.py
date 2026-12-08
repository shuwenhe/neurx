#!/usr/bin/env python3
"""Prepare one image and start the NeurX native CUDA image conversation."""
import argparse
from contextlib import ExitStack
import importlib.util
from pathlib import Path
import struct
import subprocess
import tempfile
import time
import sys

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('qwen35_image_preprocess', ROOT / 'src/runtime/model/qwen35_image_preprocess.py')
processor = importlib.util.module_from_spec(spec)
spec.loader.exec_module(processor)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('image', type=Path, nargs='+')
    parser.add_argument('--model', type=Path, default=ROOT.parent / 'model/Qwen3.6-35B-A3B')
    parser.add_argument('--max-new-tokens', type=int, default=32)
    parser.add_argument('--max-pixels', type=int, default=65536)
    parser.add_argument('--binary', type=Path, default=ROOT / 'artifact/build/qwen35_native/qwen35_vision_chat')
    args = parser.parse_args()
    if args.max_new_tokens <= 0 or not 65536 <= args.max_pixels <= 262144:
        parser.error('max-new-tokens must be positive and max-pixels must be 65536..262144')
    if len(args.image) > 8:
        parser.error('at most eight images are supported')
    begin = time.monotonic()
    with ExitStack() as stack:
        files = []
        for path in args.image:
            with Image.open(path) as image:
                pixels, (_, gh, gw) = processor.preprocess_image(image, max_pixels=args.max_pixels)
            if gh * gw > 1024:
                parser.error('resized image exceeds 1024 visual patches')
            data = stack.enter_context(tempfile.NamedTemporaryFile(prefix='neurx-qwen35-image-', suffix='.bin'))
            data.write(struct.pack('<8sIII', b'NQ35VIS1', gh, gw, pixels.shape[1]))
            data.write(pixels.astype('<f4', copy=False).tobytes())
            data.flush()
            files.append(data.name)
        print(f"image_preprocess_s={time.monotonic() - begin:.6f}", file=sys.stderr, flush=True)
        return subprocess.run([str(args.binary), str(args.model), files[0], str(args.max_new_tokens), *files[1:]]).returncode

if __name__ == '__main__':
    raise SystemExit(main())
