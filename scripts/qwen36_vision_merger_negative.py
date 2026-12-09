#!/usr/bin/env python3
"""Run isolated production merger structural mutations against the independent CPU fixture."""
import json,pathlib,re,subprocess,sys,tempfile
root=pathlib.Path(__file__).resolve().parents[1];base=pathlib.Path('/tmp/neurx_native_multimodal_phase2/merger_fault_runs');base.mkdir(parents=True,exist_ok=True);out=pathlib.Path(tempfile.mkdtemp(prefix='run_',dir=base));print('run_directory='+str(out),flush=True);flags=['nvcc','-std=c++17','-O2','-U_FORTIFY_SOURCE','-D_FORTIFY_SOURCE=0','--fmad=false','-Xcompiler=-ffp-contract=off','-arch=sm_89','-Ibackend/platform/cuda'];model='/app/shuwen/model/Qwen3.6-35B-A3B'
def run(c):return subprocess.run(c,cwd=root,text=True,capture_output=True)
def comp(src,obj):
 r=run(flags+['-c',str(src),'-o',str(obj)]);(out/(obj.stem+'.build.log')).write_text(r.stdout+r.stderr)
 if r.returncode:raise RuntimeError('build '+str(src)+' '+r.stderr[-300:])
try:
 sources=['test/native-construction/qwen36_vision_merger_validation.cu','backend/platform/cuda/qwen35_vision_norm.cu','backend/platform/cuda/qwen35_vision_patch.cu','src/runtime/model/qwen35_vision_binding.cpp','src/runtime/model/mapped_weight_store.cpp'];objects=[]
 for i,src in enumerate(sources):obj=out/f'shared_{i}.o';comp(src,obj);objects.append(obj)
 original=(root/'backend/platform/cuda/qwen35_vision_merger.cu').read_text();edits={
 'merge_order':(' auto middle=qwen35_vision_patch_embed(normalized,',' for(size_t row=0;row<normalized.size()/h;row+=4)for(int j=0;j<h;++j)std::swap(normalized[(row+0)*h+j],normalized[(row+1)*h+j]);\n auto middle=qwen35_vision_patch_embed(normalized,'),
 'norm_after_group':(' auto normalized=qwen35_vision_layer_norm(input,get("norm.weight"),get("norm.bias"),h,1e-6f);',' auto sw=get("norm.weight"),sb=get("norm.bias");std::vector<float> ew,eb;for(int i=0;i<4;++i){ew.insert(ew.end(),sw.begin(),sw.end());eb.insert(eb.end(),sb.begin(),sb.end());}auto normalized=qwen35_vision_layer_norm(input,ew,eb,merged,1e-6f);'),
 'gelu_tanh':('0.5f*v*(1.0f+erff(v*0.7071067811865476f))','0.5f*v*(1.0f+tanhf(0.7978845608028654f*(v+0.044715f*v*v*v)))'),
 'weight_layout':(' auto middle=qwen35_vision_patch_embed(normalized,get("linear_fc1.weight"),get("linear_fc1.bias"),merged,merged);',' auto fw=get("linear_fc1.weight");for(int r=0;r<merged;++r)for(int c=r+1;c<merged;++c)std::swap(fw[size_t(r)*merged+c],fw[size_t(c)*merged+r]);auto middle=qwen35_vision_patch_embed(normalized,fw,get("linear_fc1.bias"),merged,merged);'),
 'missing_bias':('return qwen35_vision_patch_embed(middle,get("linear_fc2.weight"),get("linear_fc2.bias"),merged,out);','return qwen35_vision_patch_embed(middle,get("linear_fc2.weight"),std::vector<float>(out,0.0f),merged,out);')}
 result={}
 for name in ['baseline']+list(edits):
  s=original
  if name!='baseline':
   a,b=edits[name]
   if a not in s:raise RuntimeError('missing injection '+name)
   s=s.replace(a,b)
  f=out/(name+'.cu');f.write_text(s);obj=out/(name+'.o');comp(f,obj);binary=out/('run_'+name);r=run(['nvcc']+[str(x) for x in objects+[obj]]+['-lcrypto','-lcublas','-o',str(binary)])
  if r.returncode:raise RuntimeError('link '+name)
  r=run([str(binary),model]);(out/(name+'.log')).write_text(r.stdout+r.stderr);rows=re.findall(r'rel_l2=([\deE.+-]+).*?nonfinite=(\d+).*?max_abs_error=([\deE.+-]+)',r.stdout)
  if r.returncode or len(rows)!=4:raise RuntimeError('run '+name+' '+r.stderr)
  worst_rel=max(float(x[0]) for x in rows);worst_abs=max(float(x[2]) for x in rows);assertion=worst_rel<=2**-7 and worst_abs<=2**-7;detected=assertion if name=='baseline' else not assertion;result[name]={'process_exit':r.returncode,'assertion_exit':0 if assertion else 1,'worst_relative_l2':worst_rel,'worst_max_abs':worst_abs,'detected':detected};print(name,json.dumps(result[name]),flush=True)
 ok=all(x['detected'] for x in result.values());(out/'result.json').write_text(json.dumps({'tests':result,'detected':sum(result[x]['detected'] for x in edits),'scope':'fixed synthetic inputs; CPU BF16-stage diagnostic; thresholds are structural screens, not proof of numerical acceptance'},indent=2)+'\n');sys.exit(0 if ok else 2)
except Exception as e:print('ERROR',e,file=sys.stderr);sys.exit(1)
