from pathlib import Path
import json,numpy as np
from PIL import Image
from transformers.models.qwen2_vl.image_processing_qwen2_vl import Qwen2VLImageProcessor
p=Path(__file__).resolve().parent
proc=Qwen2VLImageProcessor.from_pretrained('/app/shuwen/model/Qwen3.6-35B-A3B',local_files_only=True,size={'shortest_edge':65536,'longest_edge':65536})
y=proc(images=Image.open('artifact/acceptance/qwen35_vision/text_card.jpg').convert('RGB'),return_tensors='np')
a=np.asarray(y['pixel_values'],dtype='float64'); b=np.fromfile(p/'capture_full/pixel_values.f32',dtype='<f4').reshape(a.shape).astype('float64'); d=b-a
res={'processor':str(type(proc)),'shape':list(a.shape),'grid':np.asarray(y['image_grid_thw']).tolist(),'max_abs':float(np.abs(d).max()),'mean_abs':float(np.abs(d).mean()),'rmse':float(np.sqrt(np.mean(d*d))),'relative_l2':float(np.linalg.norm(d)/np.linalg.norm(a)),'cosine':float(a.ravel()@b.ravel()/(np.linalg.norm(a)*np.linalg.norm(b))),'official_nonfinite':int((~np.isfinite(a)).sum()),'native_nonfinite':int((~np.isfinite(b)).sum())}
np.save(p/'official_preprocess_pixel_values.npy',a.astype('float32'))
(p/'official_preprocess_comparison.json').write_text(json.dumps(res,indent=2)+'\n');print(json.dumps(res,indent=2))
