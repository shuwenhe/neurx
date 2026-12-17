import json, os, subprocess, time, pathlib
p=pathlib.Path('reports/v1_acceptance_20261219_phase3'); src='reports/v1_acceptance_20261218_runtime_safety/cuda_init_probe.cu'
def run(cmd):
 t=time.monotonic(); x=subprocess.run(cmd,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,timeout=120); return {'command':cmd,'exit_code':x.returncode,'stdout':x.stdout,'stderr':x.stderr,'duration_s':round(time.monotonic()-t,4)}
versions={name:run(cmd) for name,cmd in {'gcc':['g++','--version'],'clang':['clang++-18','--version'],'nvcc':['nvcc','--version'],'driver':['nvidia-smi','--query-gpu=name,driver_version,memory.total,memory.free','--format=csv'],'cudart':['ldconfig','-p'],'git':['git','rev-parse','HEAD']}.items()}
versions['cudart']['stdout']='\n'.join(x for x in versions['cudart']['stdout'].splitlines() if 'libcudart' in x)
versions['environment']={k:os.environ[k] for k in ('CUDA_VISIBLE_DEVICES','CUDA_HOME','CUDA_PATH','LD_LIBRARY_PATH','LD_PRELOAD','ASAN_OPTIONS','UBSAN_OPTIONS') if k in os.environ}
(p/'00_environment.json').write_text(json.dumps(versions,indent=2)+'\n')
configs={'normal':['g++','-O1'],'gcc_asan':['g++','-O1','-fsanitize=address','-fno-omit-frame-pointer'],'clang_asan':['clang++-18','-O1','-fsanitize=address','-fno-omit-frame-pointer'],'ubsan':['g++','-O1','-fsanitize=undefined','-fno-omit-frame-pointer']}; results={}
for name,base in configs.items():
 exe='/tmp/neurx-phase3-cuda-'+name; build=run(base+['-x','c++',src,'-L/usr/lib/x86_64-linux-gnu','-lcudart','-o',exe]); item={'build':build}
 if build['exit_code']==0:
  item['linkage']=run(['ldd',exe]);item['run']=run([exe])
 results[name]=item
(p/'01_cuda_asan_minimal_reproduction.json').write_text(json.dumps(results,indent=2)+'\n')
print(json.dumps({k:v.get('run',v['build']) for k,v in results.items()},indent=2))
