import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / 'scripts/qwen36_image_qa_acceptance.py'

class AcceptanceTest(unittest.TestCase):
    def test_help_has_no_side_effects(self):
        with tempfile.TemporaryDirectory() as d:
            marker = Path(d) / 'executed'
            for name in ('make', 'nvidia-smi'):
                shim = Path(d) / name
                shim.write_text('#!/bin/sh\n/usr/bin/touch ' + str(marker) + '\nexit 99\n')
                shim.chmod(0o755)
            env = dict(os.environ, PATH=d)
            result = subprocess.run([sys.executable, str(SCRIPT), '--help', '--output-dir', str(Path(d) / 'results')], capture_output=True, text=True, timeout=10, env=env)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('--dry-run', result.stdout)
            self.assertFalse(marker.exists())
            self.assertFalse((Path(d) / 'results').exists())

    def test_ocr_preserves_generated_whitespace(self):
        spec = importlib.util.spec_from_file_location('acceptance', SCRIPT)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        result = mod.ocr_metrics('BLUE 42', ' BLUE 42 \n')
        self.assertEqual(result['raw_output'], ' BLUE 42 ')
        self.assertFalse(result['raw_exact_match'])
        self.assertTrue(result['normalized_exact_match'])
        self.assertAlmostEqual(result['raw_cer'], 2/7)

    def test_admission_rejects_ignored_compute_only_pid(self):
        spec = importlib.util.spec_from_file_location('acceptance', SCRIPT)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        processes = [{'pid': 11, 'type': 'C+G', 'name': '/usr/libexec/gnome-remote-desktop-daemon', 'memory_mib': 120},
                     {'pid': 13, 'type': 'C+G', 'name': '/tmp/unknown-model', 'memory_mib': 2000},
                     {'pid': 12, 'type': 'C', 'name': 'model', 'memory_mib': 11000}]
        active = mod.blocking_processes(processes, [11, 12, 13])
        self.assertEqual([p['pid'] for p in active], [13, 12])

    def test_stop_reason_distinguishes_limit_from_eos(self):
        spec = importlib.util.spec_from_file_location('acceptance', SCRIPT)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        self.assertEqual(mod.stop_reason('generated_tokens=32 prefill_s=1', 32, 0), 'length')
        self.assertEqual(mod.stop_reason('generated_tokens=3 prefill_s=1', 32, 0), 'eos')
        self.assertEqual(mod.stop_reason('', 32, 1), 'unknown')

    def test_raw_cer(self):
        spec = importlib.util.spec_from_file_location('acceptance', SCRIPT)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        for prediction, expected in [('BLUE 42', 0), ('BLUE 43', 1/7), ('BLUE', 3/7), ('BLUE 420', 1/7)]:
            self.assertAlmostEqual(mod.cer('BLUE 42', prediction), expected)

if __name__ == '__main__':
    unittest.main()
