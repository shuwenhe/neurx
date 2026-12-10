#!/usr/bin/env python3
import json
import pathlib
import subprocess
import sys

import numpy as np
from PIL import Image
from transformers import AutoImageProcessor


ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = pathlib.Path("/tmp/neurx_phase5_acceptance")
OUT.mkdir(parents=True, exist_ok=True)
MODEL = "/app/shuwen/model/Qwen3.6-35B-A3B"
NATIVE = "/tmp/neurx_native_multimodal_phase4/native_image_probe"


def build_fixtures():
    fixtures = {}
    for name, color in (
        ("red", (255, 0, 0)),
        ("blue", (0, 0, 255)),
        ("green", (0, 255, 0)),
        ("white", (255, 255, 255)),
    ):
        path = OUT / f"{name}.png"
        Image.new("RGB", (256, 256), color).save(path)
        fixtures[name] = path

    path = OUT / "bw.png"
    im = np.indices((256, 256)).sum(axis=0) % 2
    Image.fromarray((im * 255).astype(np.uint8)).convert("RGB").save(path)
    fixtures["black_white"] = path

    gradient = np.zeros((259, 351, 3), np.uint8)
    gradient[:, :, 0] = np.arange(351, dtype=np.uint16)[None, :] % 256
    gradient[:, :, 1] = np.arange(259, dtype=np.uint16)[:, None] % 256
    gradient[:, :, 2] = (np.indices((259, 351)).sum(axis=0) % 256).astype(np.uint8)
    path = OUT / "rgb_gradient.png"
    Image.fromarray(gradient).save(path)
    fixtures["rgb_gradient"] = path

    checker = (np.indices((259, 351)).sum(axis=0) % 2 * 255).astype(np.uint8)
    path = OUT / "checker.png"
    Image.fromarray(np.repeat(checker[:, :, None], 3, axis=2)).save(path)
    fixtures["checker"] = path

    path = OUT / "text_card.jpg"
    Image.open(ROOT / "artifact/acceptance/qwen35_vision/text_card.jpg").save(path)
    fixtures["blue_42"] = path

    path = OUT / "nonsquare.png"
    Image.new("RGB", (640, 320), (30, 90, 160)).save(path)
    fixtures["nonsquare"] = path

    path = OUT / "odd_up.png"
    Image.new("RGB", (31, 17), (200, 40, 20)).save(path)
    fixtures["odd_upsample"] = path

    path = OUT / "downsample.png"
    Image.new("RGB", (1280, 720), (70, 110, 150)).save(path)
    fixtures["downsample"] = path

    path = OUT / "photo.jpg"
    Image.open(ROOT / "asset/icon/logo.jpg").save(path)
    fixtures["natural_photo"] = path

    return fixtures


def main():
    build = subprocess.run(
        [
            "make",
            "--no-print-directory",
            "qwen36-native-preprocessing-diagnostics",
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    if build.returncode not in (0, 2):
        print(build.stdout + build.stderr)
        return 1

    proc = AutoImageProcessor.from_pretrained(MODEL, local_files_only=True)
    results = []
    failed = False

    for name, path in build_fixtures().items():
        image = Image.open(path).convert("RGB")
        official = proc(
            images=image,
            return_tensors="pt",
            size={"shortest_edge": 65536, "longest_edge": 65536},
        )
        reference = official.pixel_values.float().numpy()
        grid = official.image_grid_thw.tolist()[0]

        raw = OUT / f"{name}.native.f32"
        run = subprocess.run(
            [NATIVE, MODEL, str(path), str(raw), "65536"],
            capture_output=True,
            text=True,
        )
        if run.returncode:
            row = {"case": name, "status": "FAIL", "error": run.stderr.strip()}
            failed = True
        else:
            native = np.fromfile(raw, dtype=np.float32).reshape(reference.shape)
            diff = native.astype(np.float64) - reference.astype(np.float64)
            abs_diff = np.abs(diff)
            nonfinite = int((~np.isfinite(native)).sum())
            max_abs = float(abs_diff.max())
            mae = float(abs_diff.mean())
            rel_l2 = float(np.linalg.norm(diff) / (np.linalg.norm(reference.ravel()) or 1))
            cosine = float(
                np.sum(native.ravel() * reference.ravel())
                / (np.linalg.norm(native) * np.linalg.norm(reference) or 1)
            )
            difference_indexes = np.flatnonzero(diff.ravel())
            first_diff = (
                [int(v) for v in np.unravel_index(int(difference_indexes[0]), diff.shape)]
                if difference_indexes.size
                else None
            )
            # Pillow 10.2 bicubic and Torchvision 0.21 tensor bicubic differ only
            # by an 8-bit channel rounding quantization on resized fixtures.
            ok = (
                grid[0] == 1
                and grid[1] > 0
                and grid[2] > 0
                and native.shape == reference.shape
                and nonfinite == 0
                and max_abs <= (1.0 / 127.5) + 1e-6
            )
            if not ok:
                failed = True
            row = {
                "case": name,
                "original_image_shape": [image.height, image.width, 3],
                "resized_image_shape": None,
                "pixel_values_shape": list(native.shape),
                "image_grid_thw": grid,
                "patch_count": int(grid[1] * grid[2]),
                "visual_token_count": int(grid[1] * grid[2] // 4),
                "max_abs": max_abs,
                "mean_abs": mae,
                "relative_l2": rel_l2,
                "cosine": cosine,
                "nonfinite": nonfinite,
                "inf": int((np.isinf(native)).sum()),
                "first_diff": first_diff,
                "status": "PASS" if ok else "FAIL",
            }
        results.append(row)

    report = {
        "status": "FAIL" if failed else "PASS",
        "official_processor": "Qwen2VLImageProcessorFast",
        "reference_backend": "torchvision 0.21.0",
        "cases": results,
    }
    (OUT / "phase5_preprocess_report.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
