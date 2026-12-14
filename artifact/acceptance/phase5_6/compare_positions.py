import json
from pathlib import Path
import numpy as np, torch
from transformers import AutoConfig
from transformers.models.qwen3_5_moe.modeling_qwen3_5_moe import Qwen3_5MoeModel
p=Path(__file__).resolve().parent; c=p/'capture_full'
class Minimal:
    config=AutoConfig.from_pretrained('/app/shuwen/model/Qwen3.6-35B-A3B',local_files_only=True)
    get_vision_position_ids=Qwen3_5MoeModel.get_vision_position_ids
ids=torch.tensor(np.fromfile(c/'input_ids.i32',dtype='<i4').astype(np.int64)).reshape(1,-1)
mask=torch.tensor(np.fromfile(c/'image_token_mask.i32',dtype='<i4').astype(np.int64)).reshape(1,-1)
grid=torch.tensor([[1,10,22]])
pos,delta=Qwen3_5MoeModel.get_rope_index(Minimal(),input_ids=ids,mm_token_type_ids=mask,image_grid_thw=grid)
native=np.fromfile(c/'position_ids.i32',dtype='<i4').reshape(3,-1); d=np.fromfile(c/'mrope_delta.i32',dtype='<i4')
a=pos.numpy().reshape(3,-1); official_delta=delta.numpy().ravel()
result={'position_shape':list(native.shape),'position_equal':bool(np.array_equal(native,a)),'position_mismatches':int(np.count_nonzero(native!=a)),'native_delta':d.tolist(),'official_delta':official_delta.tolist(),'delta_equal':bool(np.array_equal(d,official_delta)),'reference':'Transformers 5.3.0 Qwen3_5MoeModel.get_rope_index; same native token ids and image mask'}
(p/'position_comparison.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
