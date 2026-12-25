#!/usr/bin/env python3
"""Compare complete standalone generation records, including EOS position."""
import sys
from pathlib import Path

def read(path):
    text = Path(path).read_text(encoding='utf-8')
    fields = {}
    for line in text.splitlines():
        if '=' in line:
            key, value = line.split('=', 1)
            fields[key] = value
    fields['output'] = text.split('\noutput=', 1)[1].split('\ntokenizer_ms=', 1)[0]
    return fields

def main(a, b):
    left, right = read(a), read(b)
    for key in ('model', 'prompt', 'system', 'serialized_prompt', 'prompt_ids', 'generated_ids', 'stop', 'output'):
        if left[key] != right[key]:
            raise ValueError('mismatched ' + key)
    ids = [int(value) for value in left['generated_ids'].split(',')]
    eos = [i for i, value in enumerate(ids) if value in (154820, 154827, 154829)]
    if left['stop'] != 'eos' or eos != [len(ids) - 1]:
        raise ValueError('expected a single terminal EOS')
    print(f'PASS exact prompt IDs, {len(ids)} generated IDs, EOS position {eos[0]}, and output')

if __name__ == '__main__':
    try:
        main(*sys.argv[1:])
    except (ValueError, KeyError, IndexError, TypeError) as error:
        print('FAIL:', error, file=sys.stderr)
        sys.exit(1)
