# Architecture mapping — PARTIAL

The GGUF uses `general.architecture=deepseek2`; the publisher calls the model `glm4_moe_lite`. The [publisher config](https://huggingface.co/zai-org/GLM-4.7-Flash/raw/main/config.json) and [model implementation](https://raw.githubusercontent.com/huggingface/transformers/main/src/transformers/models/glm4_moe_lite/modeling_glm4_moe_lite.py) describe MLA originating in DeepSeek V2. This explains a plausible shared format family but does not prove the GGUF conversion, tensor permutations, numerics or tokenizer are correct. The mapping below is inferred from names and dimensions; no numerical layer parity has been performed.

The complete 844-name inventory is `GGUF_INVENTORY.txt`. Family count: three global tensors; 47 each for nine attention tensors and FFN norm; three dense FFN tensors on layer 0; eight router/expert/shared tensor families on each layer 1–46. Dimensions are GGUF order (fastest dimension first), not framework shape order. Every family is listed below; individual dimension checks for every layer against metadata remain outstanding.

| GGUF tensor or family | GGUF dimensions | Proposed publisher role |
|---|---|---|
| token_embd.weight | [2048,154880] | model.embed_tokens |
| output_norm.weight; output.weight | [2048]; [2048,154880] | final norm; lm_head |
| blk.N.attn_norm.weight; ffn_norm.weight | [2048]; [2048] | input and post-attention RMSNorm |
| blk.N.attn_q_a.weight; attn_q_a_norm.weight; attn_q_b.weight | [2048,768]; [768]; [768,5120] | q_a_proj, q_a_layernorm, q_b_proj |
| blk.N.attn_kv_a_mqa.weight; attn_kv_a_norm.weight | [2048,576]; [512] | kv_a_proj_with_mqa; kv_a_layernorm |
| blk.N.attn_k_b.weight; attn_v_b.weight | [192,512,20]; [512,256,20] | split/rearranged kv_b_proj key and value; exact transforms unverified |
| blk.N.attn_output.weight | [5120,2048] | o_proj |
| blk.0.ffn_gate/up/down.weight | [2048,10240], [2048,10240], [10240,2048] | dense layer 0 gate/up/down |
| blk.N.ffn_gate_inp.weight; exp_probs_b.bias | [2048,64]; [64] | router weight; expert selection correction bias |
| blk.N.ffn_gate/up/down_exps.weight | [2048,1536,64], [2048,1536,64], [1536,2048,64] | 64 routed expert gate/up/down projections |
| blk.N.ffn_gate/up/down_shexp.weight | [2048,1536], [2048,1536], [1536,2048] | shared expert gate/up/down projections |

The source config specifies 47 layers, one initial dense layer, 64 routed experts, four selected and one shared expert, hidden 2048, dense FFN 10240, expert FFN 1536, 20 heads, q rank 768, kv rank 512, non-RoPE/rotary key dimensions 192/64, value dimension 256, RMS epsilon 1e-5, context 202752 and RoPE base 1e6. The implementation applies sigmoid to router logits, adds correction bias for selection, uses uncorrected sigmoid probabilities for selected weights, normalizes them, and scales by 1.8. RoPE is applied to the 64 rotary dimensions; interleaving and GGUF weight layout require explicit conversion verification. Compressed KV and rotary key are cached before expansion. GGUF `head_count_kv=1` describes its latent representation and must not be equated mechanically with the publisher's 20 expanded KV heads.

Tokenizer metadata says GPT-2-style with `glm4` pretokenization, 154880 tokens, 321649 merges; BOS 154822, EOS/pad/unknown 154820, EOT 154827, EOM 154829. Publisher EOS list includes 154820/154827/154829. Actual special-token segmentation, chat template rendering, conversion transformations and semantic parity are NOT TESTED. Each claimed family-to-operator mapping must be checked against original weights and a trusted conversion specification before execution.

## P0.2 inventory cross-check — PARTIAL

`python3 tests/glm47/validate_inventory_shapes.py reports/glm47/GGUF_INVENTORY.txt` exited 0: all 844 *previously recorded* names and dimensions matched a checkpoint-specific manifest. A first attempt exited 1 because it incorrectly assumed every routed/shared down projection was Q6_K; inspection showed those weights are mixed Q4_K/Q6_K by layer, so the manifest now permits either for those families. This checks the saved inventory, not an independently re-read or cryptographically authenticated file, and does not establish conversion permutations or operator parity. Typed metadata was additionally read directly from the real file: 47 layers, 64 experts, vocabulary and merge counts, and BOS/EOS matched the expected values. Tokenizer behavior and full mapping remain unverified.
