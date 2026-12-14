from pathlib import Path
import subprocess,shlex
p=Path(__file__).resolve().parent;q=p.parent/'phase5_6';sources=['backend/platform/cuda/qwen35_vision_encoder.cu','backend/platform/cuda/qwen35_vision_position.cpp','backend/platform/cuda/qwen35_vision_block.cu','backend/platform/cuda/qwen35_vision_merger.cu','backend/platform/cuda/qwen35_vision_norm.cu','backend/platform/cuda/qwen35_vision_mlp.cu','backend/platform/cuda/qwen35_vision_patch.cu','src/runtime/model/qwen35_vision_binding.cpp','src/runtime/model/mapped_weight_store.cpp']
for name in ['score','probability']:
 cmd=['nvcc','-std=c++17','-O2','-lineinfo','-U_FORTIFY_SOURCE','-D_FORTIFY_SOURCE=0','--fmad=false','-arch=sm_80','-I.','-Ibackend/platform/cuda',str(q/'candidate_encoder.cu'),str(q/f'candidate_{name}.cu'),*sources,'-lcrypto','-lcublas','-o',str(p/f'encoder_final_{name}')];(p/f'build_final_{name}.command.txt').write_text(shlex.join(cmd)+'\n');r=subprocess.run(cmd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True);(p/f'build_final_{name}.log').write_text(r.stdout);print(name,'exit',r.returncode,flush=True)
 if r.returncode:raise SystemExit(r.returncode)
