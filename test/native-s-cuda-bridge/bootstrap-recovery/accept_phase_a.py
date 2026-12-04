#!/usr/bin/env python3
"""Isolated Phase A checks; seed-hosted suite results are explicitly labelled."""
from pathlib import Path
import hashlib, json, os, shutil, subprocess, sys, time
compiler, out = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
root = Path(__file__).resolve().parents[3]
sroot = Path('/app/shuwen/s')
env = dict(os.environ, S_SOURCE_ROOT=str(sroot), S_COMPILER=str(compiler), TMPDIR=str(out))
results = []
def run(name, args, cwd, *, expected=0, seconds=180, extra_env=None):
    start=time.monotonic()
    try:
        p=subprocess.run(list(map(str,args)),cwd=cwd,env=env if extra_env is None else dict(env,**extra_env),stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=seconds)
        rc=p.returncode; output=p.stdout
    except subprocess.TimeoutExpired as e:
        rc=124; output=(e.stdout or b'').decode(errors='replace') if isinstance(e.stdout,bytes) else (e.stdout or '')
    (out/f'{name}.log').write_text(output)
    status='PASS' if rc==expected else ('BLOCKED' if rc==124 else 'FAIL')
    results.append(dict(name=name,status=status,exit_code=rc,expected_exit=expected,elapsed_seconds=round(time.monotonic()-start,3),command=list(map(str,args)),log=str(out/f'{name}.log')))
    print(f'{name}: {status} (exit {rc})',flush=True)
    return rc,output

def command_output(args,cwd):
    return subprocess.check_output(args,cwd=cwd,text=True).strip()
meta={'s_head':command_output(['git','rev-parse','HEAD'],sroot),'neurx_head':command_output(['git','rev-parse','HEAD'],root),
      's_status':command_output(['git','status','--short'],sroot),'neurx_status':command_output(['git','status','--short'],root),
      'compiler':str(compiler),'compiler_sha256':hashlib.sha256(compiler.read_bytes()).hexdigest(),'results':results,
      'bootstrap_stage2_stage3_stage4':'NOT RUN by this regression script'}
for label, fixture in [('phase_a','external-call/phase_a'),('extended','bootstrap-recovery/phase_a_extended'),('signed','bootstrap-recovery/phase_a_signed'),('abi','bootstrap-recovery/phase_a_abi'),('counts','bootstrap-recovery/phase_a_counts')]:
    src=root/'test/native-s-cuda-bridge'/fixture
    wd=out/label; wd.mkdir(); shutil.copy2(src/'main.s',wd/'main.s')
    obj=wd/'test.o'
    rc,_=run(f'{label}_compile',[compiler,'--emit-native-object','main.s',obj],wd)
    if rc:
        continue
    for kind,args in [('symbols',['readelf','-Ws',obj]),('relocations',['readelf','-r',obj])]: run(f'{label}_{kind}',args,wd)
    names={'phase_a':['bridge_zero','bridge_negative','bridge_sum7'], 'extended':['bridge_min','bridge_max','bridge_sum6','bridge_sum8'], 'signed':['bridge_identity','bridge_edges8'], 'abi':['alignment0','alignment7','alignment8'], 'counts':['bridge_two','bridge_three','bridge_four','bridge_five']}[label]
    syms=(out/f'{label}_symbols.log').read_text(); relocs=(out/f'{label}_relocations.log').read_text()
    checks=all(('UND '+n in ' '.join(syms.split()) and 'R_X86_64_PLT32' in relocs and n in relocs) for n in names)
    results.append(dict(name=f'{label}_elf_contract',status='PASS' if checks else 'FAIL',expected_symbols=names))
    rc,_=run(f'{label}_link',['cc','-no-pie',src/'host.c',obj,'-o',wd/'test'],wd)
    if rc==0: run(f'{label}_run',[wd/'test'],wd)
for name,src in [('float','extern "libc:bridge_float" func bridge_float(float x) float\nfunc main() int { float x = bridge_float(1.0); return 0 }\n'),('bad_symbol','extern "libc:bad;symbol" func invalid_name() int\nfunc main() int { return invalid_name() }\n')]:
    wd=out/name; wd.mkdir(); (wd/'main.s').write_text('package main\n'+src)
    rc,msg=run(f'{name}_rejection',[compiler,'--emit-native-object','main.s',wd/'test.o'],wd,expected=1)
    phrase='unsupported external parameter' if name=='float' else 'invalid external symbol'
    if rc==1 and phrase not in msg: results[-1]['status']='FAIL'; results[-1]['reason']='wrong diagnostic'
# The upstream suite scripts may use seed hosted harnesses; they are labelled and not native-bootstrap evidence.
suites=[
 ('lexer','test/native-bootstrap-diagnostic/frontend_lexer_native_check.sh',False),
 ('parser','test/native-bootstrap-diagnostic/canonical_frontend_parser_check.sh',True),
 ('parser_ast','test/native-bootstrap-diagnostic/canonical_parser_ast_check.sh',False),
 ('semantic','test/native-bootstrap-diagnostic/canonical_semantic_diagnostics_check.sh',False),
 ('semantic_types','test/native-bootstrap-diagnostic/canonical_semantic_ast_check.sh',False),
 ('external_contract','test/native-bootstrap-diagnostic/canonical_external_contract_check.sh',True),
 ('mir_validation','test/program-ir/check.sh',False),
 ('ssa_lower_validation','test/function-ssa/check.sh',False),
 ('ssa_interface','test/native-bootstrap-diagnostic/canonical_backend_ssa_interface_check.sh',False),
 ('mir_aggregate','test/native-bootstrap-diagnostic/canonical_aggregate_mir_check.sh',False),
 ('mir_bitwise','test/native-bootstrap-diagnostic/canonical_bitwise_mir_check.sh',False),
 ('mir_cfg','test/native-bootstrap-diagnostic/canonical_cfg_mir_check.sh',False),
 ('mir_enum','test/native-bootstrap-diagnostic/canonical_enum_mir_check.sh',False),
 ('borrow_discard','test/native-bootstrap-diagnostic/native_discard_borrow_check.sh',False),
 ('borrow_generic_caller','test/native-bootstrap-diagnostic/native_generic_caller_borrow_check.sh',False),
 ('native_backend','test/native-codegen/check.sh',False),
 ('native_frontend','test/native-frontend/check.sh',False),
 ('borrow_field_alias','test/native-bootstrap-diagnostic/native_field_reborrow_check.sh',False),
 ('external_signature','test/native-external-abi/run_signature_metadata.sh',False),
 ('external_metadata','test/native-external-abi/run_metadata_lowering.sh',False),
]
for name,path,pass_compiler in suites:
    args=['bash',sroot/path]
    if pass_compiler: args.append(compiler)
    run(name,args,sroot,seconds=180)
# The upstream record-borrow suite writes to a fixed .bootstrap directory; redirect only its isolated work directory.
script=(sroot/'test/native-bootstrap-diagnostic/native_record_borrow_check.sh').read_text()
script=script.replace('root=$(cd "$(dirname "$0")/../.." && pwd)',f'root={sroot}',1).replace('work="$root/.bootstrap/native-record-borrow"',f'work={out}/record_borrow_work',1)
copy=out/'record_borrow_isolated.sh'; copy.write_text(script)
run('borrow_escape_alias_effect_forged_ir',['bash',copy],sroot,seconds=180)
(out/'summary.json').write_text(json.dumps(meta,ensure_ascii=False,indent=2)+'\n')
print(f'summary: {out / "summary.json"}',flush=True)
print('Full Phase A acceptance is not established by this regression script; bootstrap and complete suite evidence are required.',flush=True)
sys.exit(1 if any(r['status']!='PASS' for r in results) else 2)
