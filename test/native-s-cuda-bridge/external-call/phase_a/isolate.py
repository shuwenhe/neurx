from pathlib import Path
import sys
root = Path('/app/shuwen/s/src/cmd/compile/internal')
ssa = (root / 'ssa/program.s').read_text()
code = (root / 'codegen/amd64_program.s').read_text()
def extract(src, kind, name):
    start = src.index(kind + ' ' + name + (' {' if kind == 'struct' else '('))
    return src[start:src.index('\n}', start) + 2]
parts = ['package main', 'extern "intrinsic" func __host_byte_at(string source, int index) int']
for name in ('function_ssa_value', 'function_ssa_block', 'function_ssa_function', 'function_ssa_call', 'function_ssa_global', 'function_ssa_record', 'function_ssa_program'):
    parts.append(extract(ssa, 'struct', name))
for name in ('ssa_function_index', 'ssa_value_index', 'ssa_function_external'):
    parts.append(extract(ssa, 'func', name))
for name in ('amd64_integer', 'amd64_function_name', 'amd64_register', 'amd64_slot', 'amd64_call_target', 'amd64_emit_call_with_values', 'amd64_external_error'):
    parts.append(extract(code, 'func', name))
driver = Path(__file__).with_name(sys.argv[2] if len(sys.argv) > 2 else 'isolate_driver.s').read_text()
parts.append(driver[driver.index('\n') + 1:])
Path(sys.argv[1]).write_text('\n\n'.join(parts) + '\n')
