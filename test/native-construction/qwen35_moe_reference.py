import json
import struct
from pathlib import Path
import numpy as np


def _bf16(values):
    a=np.asarray(values,dtype=np.float32)
    bits=a.view(np.uint32)
    words=((bits+np.uint32(0x7fff)+((bits>>16)&1))>>16).astype(np.uint32)
    return (words<<16).view(np.float32)


class _ShardCache:
    def __init__(self,model_dir:Path):
        self.model_dir=model_dir
        self.index=json.loads((model_dir/'model.safetensors.index.json').read_text())['weight_map']
        self.headers={}

    def _header(self,shard):
        if shard in self.headers:
            return self.headers[shard]
        p=self.model_dir/shard
        with p.open('rb') as f:
            n=struct.unpack('<Q',f.read(8))[0]
            h=json.loads(f.read(n))
        self.headers[shard]=(n,h)
        return self.headers[shard]

    def tensor(self,name):
        shard=self.index[name]
        n,h=self._header(shard)
        t=h[name]
        start,end=t['data_offsets']
        shape=t['shape']
        with (self.model_dir/shard).open('rb') as f:
            f.seek(8+n+start)
            raw=f.read(end-start)
        a=np.frombuffer(raw,dtype=np.uint16).astype(np.uint32)<<16
        return a.view(np.float32).reshape(shape)

    def expert(self,name,expert_id:int):
        full=self.tensor(name)
        return full[expert_id]


def make_cache(model_dir:Path):
    return _ShardCache(model_dir)


def _silu(x):
    return x/(1.0+np.exp(-x))


def moe_reference(payload:dict):
    h=payload['hidden'];experts=payload['experts'];top_k=payload['top_k']
    inter=payload['intermediate'];shared_inter=payload['shared_intermediate']
    x=_bf16(np.asarray(payload['x'],dtype=np.float32).reshape(-1,h))
    router=_bf16(np.asarray(payload['router'],dtype=np.float32).reshape(experts,h))
    shared_gate=_bf16(np.asarray(payload['shared_gate'],dtype=np.float32).reshape(h))
    shared_gate_proj=_bf16(np.asarray(payload['shared_gate_proj'],dtype=np.float32).reshape(shared_inter,h))
    shared_up_proj=_bf16(np.asarray(payload['shared_up_proj'],dtype=np.float32).reshape(shared_inter,h))
    shared_down_proj=_bf16(np.asarray(payload['shared_down_proj'],dtype=np.float32).reshape(h,shared_inter))
    sparse='experts_gate_up_map' in payload
    if sparse:
        eg={int(k):_bf16(np.asarray(v,dtype=np.float32).reshape(2*inter,h)) for k,v in payload['experts_gate_up_map'].items()}
        ed={int(k):_bf16(np.asarray(v,dtype=np.float32).reshape(h,inter)) for k,v in payload['experts_down_map'].items()}
    else:
        eg=[_bf16(np.asarray(v,dtype=np.float32).reshape(2*inter,h)) for v in payload['experts_gate_up']]
        ed=[_bf16(np.asarray(v,dtype=np.float32).reshape(h,inter)) for v in payload['experts_down']]

    logits_fp32=(x@router.T).astype(np.float32)
    logits=_bf16(logits_fp32).astype(np.float32)
    probs=np.exp(logits_fp32-logits_fp32.max(axis=-1,keepdims=True))
    probs/=probs.sum(axis=-1,keepdims=True)
    top_idx=np.argsort(-probs,axis=-1,kind='stable')[:,:top_k]
    top_p=np.take_along_axis(probs,top_idx,axis=-1)
    top_w=_bf16(top_p/top_p.sum(axis=-1,keepdims=True)).astype(np.float32)
    routed=np.zeros_like(x,dtype=np.float32)
    shared=np.zeros_like(x,dtype=np.float32)
    first_expert_gate=first_expert_up=first_expert_silu=first_expert_down=None
    first_shared_gate=first_shared_pre_gate=first_shared_up=first_shared_down=None
    for t in range(x.shape[0]):
        for s in range(top_k):
            e=int(top_idx[t,s]);w=float(top_w[t,s])
            gate_up=eg[e] if sparse else eg[e]
            down=ed[e] if sparse else ed[e]
            gate=(x[t]@gate_up[:inter].T).astype(np.float32)
            up=(x[t]@gate_up[inter:].T).astype(np.float32)
            if t==0 and s==0:
                first_expert_gate=gate.copy()
                first_expert_up=up.copy()
                first_expert_silu=_silu(gate).astype(np.float32)
                first_expert_down=((first_expert_silu*first_expert_up)@down.T).astype(np.float32)
            routed[t]+=w*((_silu(gate)*up)@down.T)
        sg=float(1.0/(1.0+np.exp(-(x[t]@shared_gate))))
        gg=(x[t]@shared_gate_proj.T).astype(np.float32)
        uu=(x[t]@shared_up_proj.T).astype(np.float32)
        sd=((_silu(gg)*uu)@shared_down_proj.T).astype(np.float32)
        if t==0:
            first_shared_gate=np.asarray([sg],dtype=np.float32)
            first_shared_pre_gate=gg.copy()
            first_shared_up=uu.copy()
            first_shared_down=sd.copy()
        shared[t]=sg*sd
    out=_bf16(routed+shared).astype(np.float32)
    return {
        'router_logits':_bf16(logits).reshape(-1).tolist(),
        'top_indices':top_idx.astype(np.int32).reshape(-1).tolist(),
        'top_weights':top_w.reshape(-1).tolist(),
        'first_expert_gate':_bf16(first_expert_gate).reshape(-1).tolist(),
        'first_expert_up':_bf16(first_expert_up).reshape(-1).tolist(),
        'first_expert_silu':_bf16(first_expert_silu).reshape(-1).tolist(),
        'first_expert_down':_bf16(first_expert_down).reshape(-1).tolist(),
        'first_shared_gate':_bf16(first_shared_gate).reshape(-1).tolist(),
        'first_shared_pre_gate':_bf16(first_shared_pre_gate).reshape(-1).tolist(),
        'first_shared_up':_bf16(first_shared_up).reshape(-1).tolist(),
        'first_shared_down':_bf16(first_shared_down).reshape(-1).tolist(),
        'routed_output':_bf16(routed).reshape(-1).tolist(),
        'shared_output':_bf16(shared).reshape(-1).tolist(),
        'output':out.reshape(-1).tolist(),
    }


def model_payload(model_dir:Path,layer:int,x:np.ndarray,cache=None):
    cfg=json.loads((model_dir/'config.json').read_text())['text_config']
    cache=cache if cache is not None else _ShardCache(model_dir)
    p=f'model.language_model.layers.{layer}.mlp.'
    payload=dict(
        hidden=cfg['hidden_size'],
        experts=cfg['num_experts'],
        top_k=cfg['num_experts_per_tok'],
        intermediate=cfg['moe_intermediate_size'],
        shared_intermediate=cfg['shared_expert_intermediate_size'],
        x=_bf16(x.astype(np.float32)).reshape(-1).tolist(),
        router=cache.tensor(p+'gate.weight').reshape(-1).tolist(),
        shared_gate=cache.tensor(p+'shared_expert_gate.weight').reshape(-1).tolist(),
        shared_gate_proj=cache.tensor(p+'shared_expert.gate_proj.weight').reshape(-1).tolist(),
        shared_up_proj=cache.tensor(p+'shared_expert.up_proj.weight').reshape(-1).tolist(),
        shared_down_proj=cache.tensor(p+'shared_expert.down_proj.weight').reshape(-1).tolist(),
    )
    router=np.asarray(payload['router'],dtype=np.float32).reshape(payload['experts'],payload['hidden'])
    logits=(np.asarray(payload['x'],dtype=np.float32).reshape(-1,payload['hidden'])@router.T).astype(np.float32)
    probs=np.exp(logits-logits.max(axis=-1,keepdims=True));probs/=probs.sum(axis=-1,keepdims=True)
    top_idx=np.argsort(-probs,axis=-1,kind='stable')[:,:payload['top_k']]
    needed=sorted({int(e) for e in top_idx.reshape(-1)})
    payload['experts_gate_up_map']={str(e):cache.expert(p+'experts.gate_up_proj',e).reshape(-1).tolist() for e in needed}
    payload['experts_down_map']={str(e):cache.expert(p+'experts.down_proj',e).reshape(-1).tolist() for e in needed}
    return payload

