"""Real Qwen checkpoint position interpolation versus Transformers BF16 semantics."""
import json, os, subprocess, tempfile, unittest
from pathlib import Path
import numpy as np
try:
 import torch
 from safetensors import safe_open
 from transformers import AutoConfig
 from transformers.models.qwen3_5_moe.modeling_qwen3_5_moe import Qwen3_5MoeVisionModel
 REFERENCE_AVAILABLE=True
except ImportError:
 REFERENCE_AVAILABLE=False
ROOT=Path(__file__).resolve().parents[2]
MODEL=Path(os.environ.get('NEURX_QWEN35_MODEL','/app/shuwen/model/Qwen3.6-35B-A3B'))

@unittest.skipUnless(REFERENCE_AVAILABLE and (MODEL/'model.safetensors.index.json').exists(),'reference dependencies or real checkpoint unavailable')
class OfficialPositionTest(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.temp=tempfile.TemporaryDirectory(); cls.binary=Path(cls.temp.name)/'position'
  subprocess.run(['g++','-std=c++17','-O2','-ffp-contract=off','-I'+str(ROOT),str(ROOT/'test/native-construction/qwen35_position_reference_probe.cpp'),str(ROOT/'backend/platform/cuda/qwen35_vision_position.cpp'),str(ROOT/'src/runtime/model/qwen35_vision_binding.cpp'),str(ROOT/'src/runtime/model/mapped_weight_store.cpp'),'-lcrypto','-o',str(cls.binary)],check=True)
  cls.config=AutoConfig.from_pretrained(MODEL,local_files_only=True).vision_config
  idx=json.loads((MODEL/'model.safetensors.index.json').read_text())['weight_map'];key='model.visual.pos_embed.weight'
  with safe_open(MODEL/idx[key],framework='pt',device='cpu') as f: weight=f.get_tensor(key)
  class Reference:
   fast_pos_embed_interpolate=Qwen3_5MoeVisionModel.fast_pos_embed_interpolate
  cls.ref=Reference();cls.ref.config=cls.config;cls.ref.spatial_merge_size=cls.config.spatial_merge_size;cls.ref.num_grid_per_side=int(cls.config.num_position_embeddings**0.5);cls.ref.pos_embed=torch.nn.Embedding.from_pretrained(weight)
 @classmethod
 def tearDownClass(cls): cls.temp.cleanup()
 def test_real_weights_match_official_bf16_at_multiple_grids(self):
  torch.set_default_dtype(torch.float32)
  for gh,gw in [(10,22),(16,16),(20,40)]:
   with self.subTest(grid=(gh,gw)):
    n=gh*gw*self.config.hidden_size
    x=(np.arange(n,dtype=np.float32)%251-125)/128
    inp=torch.from_numpy(x).to(torch.bfloat16);x=inp.float().numpy();input_path=Path(self.temp.name)/'input.f32';output_path=Path(self.temp.name)/'output.f32';x.tofile(input_path)
    subprocess.run([str(self.binary),str(MODEL),str(input_path),str(output_path),str(gh),str(gw)],check=True)
    with torch.no_grad():
     expected=(inp.reshape(gh*gw,-1)+self.ref.fast_pos_embed_interpolate(torch.tensor([[1,gh,gw]]))).float().numpy()
    actual=np.fromfile(output_path,dtype='<f4').reshape(expected.shape)
    self.assertTrue(np.array_equal(actual,expected),f'grid {gh}x{gw}: mismatch={np.count_nonzero(actual!=expected)} max={np.max(np.abs(actual-expected))}')
