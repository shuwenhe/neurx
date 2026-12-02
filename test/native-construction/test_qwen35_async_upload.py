import subprocess
import tempfile
from pathlib import Path
from test_qwen35_stage1 import model_fixture
ROOT=Path(__file__).resolve().parents[2]
def test_async_upload_events_and_budget():
    with tempfile.TemporaryDirectory(prefix='neurx-upload-') as d:
        path=Path(d);model_fixture(path)
        exe=path/'probe'
        cmd=['nvcc','-std=c++17','-O2','-U_FORTIFY_SOURCE','-D_FORTIFY_SOURCE=0','-arch=sm_89',str(ROOT/'test/native-construction/qwen35_async_upload_probe.cu'),str(ROOT/'backend/platform/cuda/qwen35_async_upload.cu'),str(ROOT/'src/runtime/model/mapped_weight_store.cpp'),'-lcrypto','-o',str(exe)]
        subprocess.run(cmd,check=True,capture_output=True,text=True)
        result=subprocess.run([str(exe),str(path)],check=True,capture_output=True,text=True)
        assert result.stdout.strip()=='PASS async upload event dependency and budget'
