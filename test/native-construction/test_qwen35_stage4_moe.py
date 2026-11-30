"""P2E MoE native execution gates against an independent PyTorch-style reference."""
import importlib.util
import json
import os
import subprocess
import unittest
from pathlib import Path
import numpy as np
from qwen35_moe_reference import moe_reference, model_payload, make_cache

ROOT=Path(__file__).resolve().parents[2]
BUILD=ROOT/'artifact/build/qwen35_stage4_moe'
MODEL=ROOT.parent/'model/Qwen3.6-35B-A3B'
ABS_TOL={
    'router_logits':3e-3,
    'top_weights':3e-3,
    'first_expert_gate':6e-3,
    'first_expert_up':6e-3,
    'first_expert_silu':6e-3,
    'first_expert_down':8e-3,
    'first_shared_gate':3e-3,
    'first_shared_pre_gate':6e-3,
    'first_shared_up':6e-3,
    'first_shared_down':8e-3,
    'routed_output':8e-3,
    'shared_output':8e-3,
    'output':8e-3,
}
REL_TOL=2e-2


def build_probe():
    selected=os.environ.get('QWEN35_STAGE4_MOE_PROBE')
    if selected:
        p=Path(selected).resolve()
        if not p.is_file():
            raise AssertionError('selected MoE probe is missing')
        return p
    BUILD.mkdir(parents=True,exist_ok=True)
    probe=BUILD/'probe'
    cmd=['nvcc','-std=c++17','-O2','-lineinfo','-U_FORTIFY_SOURCE','-D_FORTIFY_SOURCE=0','-arch=sm_89',
         str(ROOT/'test/native-construction/qwen35_stage4_moe_probe.cu'),
         str(ROOT/'backend/platform/cuda/hybrid_moe_bf16.cu'),
         str(ROOT/'src/runtime/model/hybrid_config.cpp'),
         str(ROOT/'src/runtime/model/mapped_weight_store.cpp'),
         str(ROOT/'src/runtime/model/architecture_registry.cpp'),
         '-lcrypto','-o',str(probe)]
    r=subprocess.run(cmd,capture_output=True,text=True,timeout=240)
    (BUILD/'build.log').write_text(' '.join(cmd)+'\n'+r.stdout+r.stderr)
    if r.returncode:
        raise AssertionError(r.stdout+r.stderr)
    return probe


def run_probe(probe,payload,model_mode=False,layer=0):
    if model_mode:
        cmd=[str(probe),'--model',str(MODEL),'--layer',str(layer)]
    else:
        cmd=[str(probe)]
    p=subprocess.run(cmd,input=json.dumps(payload),capture_output=True,text=True,timeout=300)
    if p.returncode:
        raise AssertionError(p.stdout+p.stderr)
    data=json.loads(p.stdout)
    if 'error' in data:
        raise AssertionError(data['error'])
    return data


def metrics(actual,expected):
    a=np.asarray(actual,dtype=np.float64);b=np.asarray(expected,dtype=np.float64)
    d=np.abs(a-b)
    return dict(maxabs=float(d.max()),meanabs=float(d.mean()),
                maxrel=float(np.max(d/np.maximum(np.abs(b),np.finfo(np.float32).tiny))),
                nan=int(np.isnan(a).sum()),inf=int(np.isinf(a).sum()))


class Stage4MoE(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if importlib.util.find_spec('torch') is None:
            raise unittest.SkipTest('PyTorch reference not available')
        cls.probe=build_probe()
        cls.records=[]
        cfg=json.loads((MODEL/'config.json').read_text())['text_config']
        cls.layers=cfg['num_hidden_layers']

    def synthetic_payload(self,seed,tokens=2,hidden=16,experts=16,top_k=8,inter=8,shared=6,tied=False):
        rng=np.random.default_rng(seed)
        payload=dict(hidden=hidden,experts=experts,top_k=top_k,intermediate=inter,shared_intermediate=shared)
        x=rng.standard_normal((tokens,hidden),dtype=np.float32)*0.2
        router=np.zeros((experts,hidden),dtype=np.float32) if tied else rng.standard_normal((experts,hidden),dtype=np.float32)*0.2
        payload['x']=x.reshape(-1).tolist()
        payload['router']=router.reshape(-1).tolist()
        payload['shared_gate']=(rng.standard_normal((hidden,),dtype=np.float32)*0.2).tolist()
        payload['shared_gate_proj']=(rng.standard_normal((shared,hidden),dtype=np.float32)*0.2).reshape(-1).tolist()
        payload['shared_up_proj']=(rng.standard_normal((shared,hidden),dtype=np.float32)*0.2).reshape(-1).tolist()
        payload['shared_down_proj']=(rng.standard_normal((hidden,shared),dtype=np.float32)*0.2).reshape(-1).tolist()
        payload['experts_gate_up']=[(rng.standard_normal((2*inter,hidden),dtype=np.float32)*0.2).reshape(-1).tolist() for _ in range(experts)]
        payload['experts_down']=[(rng.standard_normal((hidden,inter),dtype=np.float32)*0.2).reshape(-1).tolist() for _ in range(experts)]
        return payload

    def check_payload(self,payload,model_mode=False,layer=0,case='unknown'):
        native=run_probe(self.probe,payload,model_mode=model_mode,layer=layer)
        ref=moe_reference(payload)
        self.assertEqual(native['storage'],'BF16')
        self.assertEqual(native['accumulation'],'FP32')
        self.assertEqual(len(native['top_indices']),len(ref['top_indices']))
        np.testing.assert_array_equal(np.asarray(native['top_indices'],dtype=np.int32),
                                      np.asarray(ref['top_indices'],dtype=np.int32))
        for key in ['router_logits','top_weights',
                    'first_expert_gate','first_expert_up','first_expert_silu','first_expert_down',
                    'first_shared_gate','first_shared_pre_gate','first_shared_up','first_shared_down',
                    'routed_output','shared_output','output']:
            n=np.asarray(native[key],dtype=np.float32);r=np.asarray(ref[key],dtype=np.float32)
            self.assertEqual(n.shape,r.shape,key)
            m=metrics(n,r);m['tensor']=key;m['case']=case;m['layer']=layer;self.records.append(m)
            self.assertEqual(m['nan'],0,key);self.assertEqual(m['inf'],0,key)
            np.testing.assert_allclose(n,r,rtol=REL_TOL,atol=ABS_TOL[key],err_msg=key)

    def test_router_tied_scores_top8_deterministic(self):
        payload=self.synthetic_payload(seed=17,tokens=1,hidden=8,experts=16,top_k=8,inter=4,shared=4,tied=True)
        native=run_probe(self.probe,payload)
        self.assertEqual(native['top_indices'][:8],list(range(8)))
        weights=np.asarray(native['top_weights'][:8],dtype=np.float32)
        self.assertAlmostEqual(float(weights.sum()),1.0,places=5)

    def test_synthetic_single_and_multi_token_multi_seed(self):
        for seed,tokens in [(781,1),(2191,3),(7419,2),(913,4)]:
            with self.subTest(seed=seed,tokens=tokens):
                self.check_payload(self.synthetic_payload(seed=seed,tokens=tokens),case=f'synthetic_seed{seed}_tokens{tokens}')

    def test_synthetic_router_logits_top8_weights(self):
        payload=self.synthetic_payload(seed=404,tokens=2,hidden=24,experts=32,top_k=8,inter=12,shared=10)
        native=run_probe(self.probe,payload)
        ref=moe_reference(payload)
        np.testing.assert_allclose(native['router_logits'],ref['router_logits'],rtol=REL_TOL,atol=ABS_TOL['router_logits'])
        np.testing.assert_array_equal(np.asarray(native['top_indices'],dtype=np.int32),np.asarray(ref['top_indices'],dtype=np.int32))
        np.testing.assert_allclose(native['top_weights'],ref['top_weights'],rtol=REL_TOL,atol=ABS_TOL['top_weights'])

    def test_real_checkpoint_layer0_single_token(self):
        self.assertTrue(MODEL.is_dir(),'real model missing')
        x=np.asarray([0.125 if i%2==0 else -0.125 for i in range(2048)],dtype=np.float32).reshape(1,2048)
        payload=model_payload(MODEL,0,x)
        self.check_payload(payload,model_mode=True,layer=0,case='real_layer0_model_mode')

    def test_real_checkpoint_multiple_layers(self):
        cache=make_cache(MODEL)
        for layer in [0,1,8,16,24,32,39]:
            with self.subTest(layer=layer):
                rng=np.random.default_rng(1000+layer)
                x=(rng.standard_normal((2,2048),dtype=np.float32)*0.1).astype(np.float32)
                payload=model_payload(MODEL,layer,x,cache=cache)
                self.check_payload(payload,model_mode=True,layer=layer,case='real_multilayer_model_mode')

    def test_real_checkpoint_all_layers_single_token(self):
        cache=make_cache(MODEL)
        for layer in range(self.layers):
            with self.subTest(layer=layer):
                x=np.asarray([((i+layer)%17-8)/32.0 for i in range(2048)],dtype=np.float32).reshape(1,2048)
                payload=model_payload(MODEL,layer,x,cache=cache)
                native=run_probe(self.probe,payload,model_mode=False,layer=layer)
                ref=moe_reference(payload)
                np.testing.assert_array_equal(np.asarray(native['top_indices'],dtype=np.int32),np.asarray(ref['top_indices'],dtype=np.int32))
                np.testing.assert_allclose(native['output'],ref['output'],rtol=REL_TOL,atol=ABS_TOL['output'])
                self.records.append(dict(case='real_all_layers_payload_mode',layer=layer,tensor='output',
                                         **metrics(native['output'],ref['output'])))

    def test_boundary_batch_and_token_counts(self):
        for tokens in [1,2,16,64]:
            with self.subTest(tokens=tokens):
                payload=self.synthetic_payload(seed=4000+tokens,tokens=tokens,hidden=32,experts=32,top_k=8,inter=16,shared=8)
                self.check_payload(payload,case=f'boundary_tokens_{tokens}')

    def test_boundary_hotspot_and_topk(self):
        payload=self.synthetic_payload(seed=5101,tokens=16,hidden=32,experts=32,top_k=8,inter=16,shared=8)
        router=np.asarray(payload['router'],dtype=np.float32).reshape(32,32)
        router.fill(-20.0)
        router[3].fill(20.0)
        payload['router']=router.reshape(-1).tolist()
        self.check_payload(payload,case='boundary_hotspot_expert3')

        payload=self.synthetic_payload(seed=5102,tokens=4,hidden=24,experts=8,top_k=1,inter=12,shared=6)
        self.check_payload(payload,case='boundary_topk_1')

        payload=self.synthetic_payload(seed=5103,tokens=4,hidden=24,experts=8,top_k=8,inter=12,shared=6)
        self.check_payload(payload,case='boundary_topk_all')

    def test_boundary_shared_and_alignment(self):
        payload=self.synthetic_payload(seed=5201,tokens=8,hidden=31,experts=16,top_k=8,inter=11,shared=1)
        self.check_payload(payload,case='boundary_shared_intermediate_1')
        payload=self.synthetic_payload(seed=5202,tokens=8,hidden=33,experts=16,top_k=8,inter=13,shared=17)
        self.check_payload(payload,case='boundary_unaligned_hidden')

    def test_boundary_non_contiguous_and_repeatability(self):
        rng=np.random.default_rng(5301)
        x=rng.standard_normal((64,64),dtype=np.float32)*0.05
        x_noncontig=x[:,::2]  # non-contiguous source
        self.assertFalse(x_noncontig.flags['C_CONTIGUOUS'])
        payload=self.synthetic_payload(seed=5301,tokens=64,hidden=32,experts=32,top_k=8,inter=16,shared=8)
        payload['x']=x_noncontig.astype(np.float32).reshape(-1).tolist()
        self.check_payload(payload,case='boundary_non_contiguous_input')
        a=run_probe(self.probe,payload)
        b=run_probe(self.probe,payload)
        np.testing.assert_array_equal(np.asarray(a['top_indices'],dtype=np.int32),np.asarray(b['top_indices'],dtype=np.int32))
        np.testing.assert_allclose(a['output'],b['output'],rtol=0,atol=0)

    def test_boundary_zero_tiny_and_extreme_logits(self):
        payload=self.synthetic_payload(seed=5401,tokens=4,hidden=32,experts=16,top_k=8,inter=16,shared=8)
        payload['x']=(np.zeros((4,32),dtype=np.float32)).reshape(-1).tolist()
        self.check_payload(payload,case='boundary_zero_input')

        payload=self.synthetic_payload(seed=5402,tokens=4,hidden=32,experts=16,top_k=8,inter=16,shared=8)
        payload['x']=(np.full((4,32),1e-30,dtype=np.float32)).reshape(-1).tolist()
        self.check_payload(payload,case='boundary_tiny_input')

        payload=self.synthetic_payload(seed=5403,tokens=4,hidden=32,experts=16,top_k=8,inter=16,shared=8)
        router=np.asarray(payload['router'],dtype=np.float32).reshape(16,32)
        router[0].fill(120.0);router[1:].fill(-120.0)
        payload['router']=router.reshape(-1).tolist()
        self.check_payload(payload,case='boundary_extreme_router_logits')

    @classmethod
    def tearDownClass(cls):
        BUILD.mkdir(parents=True,exist_ok=True)
        (BUILD/'metrics.json').write_text(json.dumps(dict(records=cls.records),indent=2)+'\n')


if __name__=='__main__':
    unittest.main(verbosity=2)

