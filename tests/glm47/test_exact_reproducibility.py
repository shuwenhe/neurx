#!/usr/bin/env python3
"""Require equal complete transcripts, not merely a shared prefix."""
import subprocess
import sys
import tempfile
from pathlib import Path

root = Path(__file__).resolve().parents[2]
a = root / 'reports/glm47/P05_CONCISE_OUTPUT.txt'
b = root / 'reports/glm47/P05_CONCISE_REPEAT_OUTPUT.txt'
checker = root / 'tests/glm47/check_generation_exact.py'

def check(first, second):
    return subprocess.run([sys.executable, str(checker), str(first), str(second)], capture_output=True, text=True)

result = check(a, b)
assert result.returncode == 0, result.stderr
text = b.read_text(encoding='utf-8')
with tempfile.TemporaryDirectory() as d:
    altered = Path(d) / 'altered.txt'
    for original, replacement in [('stop=eos', 'stop=max_tokens'), ('output=大', 'output=小'), ('prompt_ids=154822', 'prompt_ids=154821'), ('generated_ids=98324', 'generated_ids=98325')]:
        assert original in text
        altered.write_text(text.replace(original, replacement, 1), encoding='utf-8')
        assert check(a, altered).returncode != 0, original
print('PASS complete transcripts match and four changed fields are rejected')
