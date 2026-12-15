"""Compare native image position construction with Transformers on CPU."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from types import SimpleNamespace
import torch
from transformers.models.qwen3_5_moe.modeling_qwen3_5_moe import Qwen3_5MoeModel

ROOT = Path(__file__).resolve().parents[2]
CPP = r'''
#include "src/runtime/model/qwen35_image_positions.h"
#include <iostream>
#include <cstdlib>
int main(int argc,char** argv) {
  auto p=neurx::runtime::model::qwen35_image_positions(atoi(argv[1]),atoi(argv[2]),atoi(argv[3]),atoi(argv[4]),2);
  for(auto v:{p.time,p.height,p.width}) { for(auto x:v) std::cout << x << " "; std::cout << "\n"; }
  std::cout << p.next_position << "\n";
}
'''
class OfficialMropeTest(unittest.TestCase):
    def test_single_image_positions_against_transformers(self):
        with tempfile.TemporaryDirectory() as td:
            d=Path(td);(d/'probe.cpp').write_text(CPP)
            subprocess.run(['g++','-std=c++17','-O2','-I',str(ROOT),str(d/'probe.cpp'),str(ROOT/'src/runtime/model/qwen35_image_positions.cpp'),'-o',str(d/'probe')],check=True)
            ref=SimpleNamespace(config=SimpleNamespace(vision_config=SimpleNamespace(spatial_merge_size=2)))
            ref.get_vision_position_ids=Qwen3_5MoeModel.get_vision_position_ids.__get__(ref)
            for prefix,suffix,h,w in [(3,4,4,6),(5,2,16,16),(7,3,10,22),(2,5,20,40)]:
                with self.subTest(grid=(1,h,w)):
                    count=(h//2)*(w//2);n=prefix+count+suffix
                    types=torch.tensor([[0]*prefix+[1]*count+[0]*suffix])
                    expected,delta=Qwen3_5MoeModel.get_rope_index(ref,torch.zeros((1,n),dtype=torch.long),types,torch.tensor([[1,h,w]]))
                    lines=subprocess.check_output([str(d/'probe'),str(prefix),str(suffix),str(h),str(w)],text=True).splitlines()
                    actual=torch.tensor([[int(v) for v in line.split()] for line in lines[:3]])
                    diff=(actual!=expected[:,0,:]).nonzero()
                    if len(diff):
                        axis,index=diff[0].tolist()
                        self.fail(f'grid={(1,h,w)} mismatches={len(diff)} first={(axis,index)} native={actual[axis,index].item()} reference={expected[axis,0,index].item()}')
                    self.assertEqual(int(lines[3])-n,delta.item())
                    self.assertEqual(int(lines[3]),n+delta.item())
