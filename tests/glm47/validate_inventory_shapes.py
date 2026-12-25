import ast,re,sys
p=sys.argv[1]; lines=open(p).read().split('tensor_listing:\n',1)[1].splitlines(); actual={}
for line in lines:
 m=re.fullmatch(r'(\S+) (\[[^]]+\]) (\d+) (\d+)',line)
 if not m: raise ValueError(line)
 name=m.group(1)
 if name in actual: raise ValueError('duplicate '+name)
 actual[name]=(ast.literal_eval(m.group(2)),int(m.group(3)))
expected={'token_embd.weight':([2048,154880],12),'output_norm.weight':([2048],0),'output.weight':([2048,154880],14)}
common={'attn_k_b.weight':([192,512,20],6),'attn_kv_a_mqa.weight':([2048,576],12),'attn_kv_a_norm.weight':([512],0),'attn_norm.weight':([2048],0),'attn_output.weight':([5120,2048],12),'attn_q_a.weight':([2048,768],12),'attn_q_a_norm.weight':([768],0),'attn_q_b.weight':([768,5120],12),'attn_v_b.weight':([512,256,20],12),'ffn_norm.weight':([2048],0)}
dense={'ffn_down.weight':([10240,2048],14),'ffn_gate.weight':([2048,10240],12),'ffn_up.weight':([2048,10240],12)}
moe={'exp_probs_b.bias':([64],0),'ffn_down_exps.weight':([1536,2048,64],14),'ffn_down_shexp.weight':([1536,2048],14),'ffn_gate_exps.weight':([2048,1536,64],12),'ffn_gate_inp.weight':([2048,64],0),'ffn_gate_shexp.weight':([2048,1536],12),'ffn_up_exps.weight':([2048,1536,64],12),'ffn_up_shexp.weight':([2048,1536],12)}
for layer in range(47):
 for k,v in {**common,**(dense if layer==0 else moe)}.items():expected[f'blk.{layer}.{k}']=v
missing=expected.keys()-actual.keys();extra=actual.keys()-expected.keys();bad={k:(expected[k],actual[k]) for k in expected.keys()&actual.keys() if expected[k][0]!=actual[k][0] or (actual[k][1]!=expected[k][1] and not (k.endswith(('ffn_down_exps.weight','ffn_down_shexp.weight')) and actual[k][1] in (12,14)))}
if missing or extra or bad: raise ValueError(f'missing={missing}, extra={extra}, mismatches={bad}')
print(f'PASS {len(actual)} recorded tensor names, shapes and type ids match checkpoint-specific manifest')
