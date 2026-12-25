# Logits numerical validation — PARTIAL

Both positions produced 154880 finite logits. Independent float64 dequantization and matrix-vector calculations checked seven rows each (0, 1, 19, 100, 1024, 154879 and the native argmax), against the independently computed final RMSNorm on the native layer-46 state. Commands:

`python3 tests/glm47/full_forward_reference.py /app/shuwen/model/GLM-4.7-Flash-GGUF/GLM-4.7-Flash-Q4_K_M.gguf /tmp/neurx_glm47_full.txt` exit 0; selected layers 0,1,23,46 absolute max errors 1.14622665e-07, 1.6059622e-07, 8.75884168e-06, 0.000259763141; final norm max 1.80246121e-06; sampled logits max 0.000100549342.

`python3 tests/glm47/full_second_reference.py /app/shuwen/model/GLM-4.7-Flash-GGUF/GLM-4.7-Flash-Q4_K_M.gguf /tmp/neurx_glm47_full.txt /tmp/neurx_glm47_second.txt` exit 0; independent expanded two-position K/V attention for selected layers 0,1,23,46 had max absolute errors 3.20250038e-07, 8.63709831e-08, 4.98749354e-07, 8.17185403e-06; final norm max 2.58709475e-06; sampled logits max 7.72706028e-05.

Both references assert <0.003 max absolute and <0.0002 relative L2 for selected layers; sampled logits assert <0.003 absolute. Full numerical logs are P04_FIRST_REFERENCE.txt and P04_SECOND_REFERENCE.txt. References use native prior boundary values and a snapshot inventory to locate model weights; they do not establish independent all-layer end-to-end equivalence, validate every logit, resolve latent epsilon / RoPE conversion provenance, or demonstrate meaningful generated text.
