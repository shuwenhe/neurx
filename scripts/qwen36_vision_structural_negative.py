#!/usr/bin/env python3
"""Compile isolated production mutations and test against an independent CPU chain."""
import json,pathlib,re,subprocess,sys,tempfile
ROOT=pathlib.Path(__file__).resolve().parents[1];baseout=pathlib.Path('/tmp/neurx_vision_phase1_2_closure/structural_runs');baseout.mkdir(parents=True,exist_ok=True);OUT=pathlib.Path(tempfile.mkdtemp(prefix='run_',dir=baseout));print('run_directory='+str(OUT),flush=True)
MODEL='/app/shuwen/model/Qwen3.6-35B-A3B';FLAGS=['nvcc','-std=c++17','-O2','-U_FORTIFY_SOURCE','-D_FORTIFY_SOURCE=0','--fmad=false','-Xcompiler=-ffp-contract=off','-arch=sm_89','-Ibackend/platform/cuda']
def run(args):return subprocess.run(args,cwd=ROOT,text=True,capture_output=True)
def compile(src,out):
 r=run(FLAGS+['-c',str(src),'-o',str(out)]);(OUT/(out.stem+'.build.log')).write_text(r.stdout+r.stderr)
 if r.returncode:raise RuntimeError('compile '+str(src)+' '+r.stderr[-1000:])
base='backend/platform/cuda/'
try:
 harness=(ROOT/'test/native-construction/qwen36_vision_1e_layer0.cu').read_text()
 # Save generated harness inside the test tree's actual relative-include context by making includes absolute.
 harness=harness.replace('"../../backend/', '"'+str(ROOT)+'/backend/').replace('"../../src/', '"'+str(ROOT)+'/src/')
 harness=harness.replace('double ma=0,ss=0,sa=0,rel=0;','double ma=0,ss=0,sa=0,rel=0,ref2=0;').replace('ss+=d*d;sa+=d;','ss+=d*d;ref2+=ref[i]*ref[i];sa+=d;').replace('<<" mean_abs="<<sa/ref.size()', '<<" relative_l2="<<std::sqrt(ss/ref2)<<" mean_abs="<<sa/ref.size()')
 (OUT/'harness.cu').write_text(harness)
 shared=[OUT/'harness.o']
 compile(OUT/'harness.cu',shared[0])
 for src in ['qwen35_vision_norm.cu','qwen35_vision_patch.cu']:
  obj=OUT/(src+'.o');compile(base+src,obj);shared.append(obj)
 for src in ['src/runtime/model/qwen35_vision_binding.cpp','src/runtime/model/mapped_weight_store.cpp']:
  obj=OUT/(pathlib.Path(src).name+'.o');compile(src,obj);shared.append(obj)
 originals={x:(ROOT/(base+'qwen35_vision_'+x+'.cu')).read_text() for x in ('attention','block','mlp')}
 # Exactly one source-level mutation per executable. None touches the repository production sources.
 edits={
 'qkv_layout':('attention','size_t scores=size_t(n)*heads*n','for(int t=0;t<n;++t)for(int j=0;j<hidden;++j)std::swap(qkv[size_t(t)*3*hidden+j],qkv[size_t(t)*3*hidden+2*hidden+j]);\n size_t scores=size_t(n)*heads*n'),
 'rope_order':('attention','int position=f<dim/4?y:xpos','int position=f<dim/4?xpos:y'),
 'attention_scale':('attention','const float scale=rsqrtf(float(dim));','const float scale=2.0f*rsqrtf(float(dim));'),
 'causal_mask':('attention','for(int k=0;k<n;++k)','for(int k=0;k<=row;++k)'),
 'missing_residual1':('block','mixed[i]=bf(mixed[i]+input[i])','mixed[i]=bf(mixed[i])'),
 'wrong_gelu':('mlp','const float y=0.5f*x*(1.0f+tanhf(0.7978845608028654f*(x+0.044715f*x*x*x)));','const float y=fmaxf(0.0f,x);'),
 'missing_residual2':('block','out[i]=bf(out[i]+mixed[i])','out[i]=bf(out[i])')}
 objects={}
 for typ,src in originals.items():
  f=OUT/(typ+'_baseline.cu');f.write_text(src);o=OUT/(typ+'_baseline.o');compile(f,o);objects[typ]=o
 for fault,(typ,old,new) in edits.items():
  src=originals[typ]
  if old not in src:raise RuntimeError('missing injection point '+fault)
  src=src.replace(old,new);f=OUT/(fault+'.cu');f.write_text(src);o=OUT/(fault+'.o');compile(f,o);objects[fault]=o
 result={}; fixture=['2','4','1']; threshold=2**-7
 for fault in ['baseline']+list(edits):
  typ=edits[fault][0] if fault!='baseline' else ''
  objs=[objects[fault] if typ==x else objects[x] for x in ('attention','block','mlp')]
  binary=OUT/('run_'+fault);r=run(['nvcc']+[str(x) for x in shared+objs]+['-lcrypto','-lcublas','-o',str(binary)])
  if r.returncode:raise RuntimeError('link '+fault+' '+r.stderr[-1000:])
  r=run([str(binary),MODEL]+fixture);(OUT/(fault+'.log')).write_text(r.stdout+r.stderr)
  m=re.search(r'reference=bf16_round_fp64_accum .*?max_abs=([0-9.eE+-]+).*?relative_l2=([0-9.eE+-]+)',r.stdout)
  if r.returncode or not m:raise RuntimeError('run '+fault+' '+r.stderr)
  maxerr,relative=map(float,m.groups());assertion=relative<=threshold
  detected=assertion if fault=='baseline' else not assertion
  result[fault]={'production_process_exit':r.returncode,'assertion_exit':0 if assertion else 1,'max_abs':maxerr,'relative_l2':relative,'limit':threshold,'detected':detected,'input':'2x4 seed1','fault_source':typ if fault!='baseline' else None}
  print(fault,json.dumps(result[fault]),flush=True)
 ok=all(v['detected'] for v in result.values())
 (OUT/'result.json').write_text(json.dumps({'scope':'fixed 2x4 input; relative-L2 screening at one BF16 epsilon; not full numerical acceptance','tests':result,'detected':sum(result[k]['detected'] for k in edits),'status':'PASS' if ok else 'FAIL'},indent=2)+'\n')
 sys.exit(0 if ok else 1)
except Exception as e:
 print('ERROR',e,file=sys.stderr);sys.exit(1)
