import json, struct, subprocess, tempfile
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[2]
MODEL=Path('/app/shuwen/model/Qwen3.6-35B-A3B')
def test_real_layer0_router():
    with tempfile.TemporaryDirectory(prefix='neurx-real-router-') as d:
        probe=Path(d)/'probe'
        names=('hybrid_config.cpp','mapped_weight_store.cpp','architecture_registry.cpp','qwen35_checkpoint_binding.cpp')
        cmd=['nvcc','-std=c++17','-O2','--fmad=false','-U_FORTIFY_SOURCE','-D_FORTIFY_SOURCE=0','-arch=sm_89','-Xcompiler=-pthread',str(ROOT/'test/native-construction/qwen35_real_router_probe.cu'),str(ROOT/'backend/platform/cuda/qwen35_weight_session.cu'),str(ROOT/'backend/platform/cuda/hybrid_moe_bf16.cu'),str(ROOT/'backend/platform/cuda/qwen35_cached_router.cu'),*[str(ROOT/'src/runtime/model'/n) for n in names],'-lcrypto','-o',str(probe)]
        subprocess.run(cmd,check=True,capture_output=True,text=True)
        result=subprocess.run([str(probe),str(MODEL)],check=True,capture_output=True,text=True)
        actual=np.array([float(x) for x in result.stdout.splitlines()],dtype=np.float32)
        name='model.language_model.layers.0.mlp.gate.weight'
        index=json.loads((MODEL/'model.safetensors.index.json').read_text())
        with (MODEL/index['weight_map'][name]).open('rb') as f:
            length=struct.unpack('<Q',f.read(8))[0]; header=json.loads(f.read(length)); item=header[name]
            assert item['dtype']=='BF16' and item['shape']==[256,2048]
            f.seek(8+length+item['data_offsets'][0]); raw=np.frombuffer(f.read(256*2048*2),dtype='<u2').astype(np.uint32)
        weights=(raw<<16).view(np.float32).reshape(256,2048)
        x=((np.arange(2048)%17-8)/16).astype(np.float32)
        expected=weights.astype(np.float64) @ x.astype(np.float64)
        print(result.stderr.strip())
        print("max_abs=",np.max(np.abs(actual-expected)),"relative_l2=",np.linalg.norm(actual-expected)/np.linalg.norm(expected),"nonfinite=",np.count_nonzero(~np.isfinite(actual)))
        assert np.isfinite(actual).all()
        assert np.max(np.abs(actual-expected)) < 2e-5
        assert np.linalg.norm(actual-expected)/np.linalg.norm(expected) < 2e-5
