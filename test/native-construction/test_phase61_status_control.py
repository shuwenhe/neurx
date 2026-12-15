"""Native-callable S session and request counters."""
from pathlib import Path
import subprocess
import tempfile
import unittest
ROOT=Path(__file__).resolve().parents[2]
class StatusControlTest(unittest.TestCase):
    def test_session_and_request_transitions(self):
        source=ROOT/'src/runtime/model/qwen35_status_control.s'
        self.assertTrue(source.is_file(),'S status control module missing')
        with tempfile.TemporaryDirectory() as td:
            d=Path(td);obj=d/'control.o';exe=d/'probe';cpp=d/'probe.cpp'
            subprocess.run(['/app/shuwen/s/bin/s','--emit-native-object',str(source),str(obj)],check=True,capture_output=True)
            cpp.write_text('extern "C" long s_native_entry(long,long); int main(){return !(s_native_entry(0,7)==7 && s_native_entry(1,7)==8 && s_native_entry(2,8)==9 && s_native_entry(3,9)==9);}')
            subprocess.run(['g++',str(cpp),str(obj),'-o',str(exe)],check=True,capture_output=True)
            subprocess.run([str(exe)],check=True)
