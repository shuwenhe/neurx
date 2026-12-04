#!/usr/bin/env python3
"""Reproduce omitted source-dependency diagnostics without changing a compiler."""
import hashlib, json, os, pathlib, subprocess, sys, tempfile
here = pathlib.Path(__file__).resolve().parent
sroot = pathlib.Path('/app/shuwen/s')
compilers = {'seed': sroot / 'bin/s_seed', 'stage1': pathlib.Path(os.environ['STAGE1']), 'stage2': pathlib.Path(os.environ['STAGE2'])}
out = pathlib.Path(tempfile.mkdtemp(prefix='s-phase-a21-', dir=os.environ.get('TMPDIR', '/tmp')))
cases = {'std_missing': ([here/'std_reference.s'], 1), 'std_prelude': ([sroot/'src/prelude/prelude.s', here/'std_reference.s'], 0), 'index_missing': ([here/'index_missing.s'], 1), 'index_decl': ([here/'index_decl.s', here/'index_missing.s'], 0)}
rows = []
for name, compiler in compilers.items():
    compiler = compiler.resolve()
    for case, (sources, expected) in cases.items():
        cmd = [str(compiler), '--compile-unit', str(out/f'{name}-{case}.out'), *map(str, sources)]
        try:
            p = subprocess.run(cmd, cwd=sroot, env=dict(os.environ, S_SOURCE_ROOT=str(sroot)), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=90)
            rc, output = p.returncode, p.stdout
        except subprocess.TimeoutExpired as e:
            rc, output = 124, str(e)
        log = out/f'{name}-{case}.log'; log.write_text(output)
        row = {'compiler': name, 'sha256': hashlib.sha256(compiler.read_bytes()).hexdigest(), 'case': case, 'command': cmd, 'exit_code': rc, 'expected_exit': expected, 'log': str(log)}
        if name == 'seed' and case == 'std_missing': row['diagnostic_match'] = "use of undeclared symbol 'std'" in output
        if name == 'seed' and case == 'index_missing': row['diagnostic_match'] = "index expression expects int index, got 'any'" in output
        rows.append(row)
        print(f'{name} {case}: exit={rc}, expected={expected}', flush=True)
(out/'summary.json').write_text(json.dumps(rows, indent=2)+'\n')
print('summary:', out/'summary.json')
sys.exit(1 if any(r['exit_code'] != r['expected_exit'] or r.get('diagnostic_match') is False for r in rows) else 0)
