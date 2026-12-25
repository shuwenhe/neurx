import pathlib, struct, subprocess, tempfile, unittest

BINARY = pathlib.Path('/tmp/neurx_glm47_gguf_test')
u32 = lambda n: struct.pack('<I', n)
u64 = lambda n: struct.pack('<Q', n)
def string(s):
    b = s.encode(); return u64(len(b)) + b
def fixture(dtype=0, offset=0, dim=2, truncate=False, duplicate=False):
    metadata = string('general.architecture') + u32(8) + string('deepseek2')
    tensor = string('weight') + u32(1) + u64(dim) + u32(dtype) + u64(offset)
    header = b'GGUF' + u32(3) + u64(2 if duplicate else 1) + u64(1) + metadata + tensor * (2 if duplicate else 1)
    header += bytes((-len(header)) % 32)
    return header + (b'' if truncate else bytes(8))
class ReaderTest(unittest.TestCase):
    def run_file(self, data):
        with tempfile.NamedTemporaryFile() as f:
            f.write(data); f.flush()
            return subprocess.run([str(BINARY), f.name], capture_output=True, text=True)
    def test_valid_tensor_and_metadata(self):
        r = self.run_file(fixture()); self.assertEqual(r.returncode, 0, r.stderr); self.assertIn('tensors=1', r.stdout); self.assertIn('architecture=deepseek2', r.stdout)
    def test_truncated_payload(self):
        self.assertNotEqual(self.run_file(fixture(truncate=True)).returncode, 0)
    def test_unknown_type(self):
        self.assertNotEqual(self.run_file(fixture(dtype=999)).returncode, 0)
    def test_misaligned_offset(self):
        self.assertNotEqual(self.run_file(fixture(offset=1)).returncode, 0)
    def test_dimension_overflow(self):
        self.assertNotEqual(self.run_file(fixture(dim=(1 << 64)-1)).returncode, 0)
    def test_duplicate_tensor(self):
        self.assertNotEqual(self.run_file(fixture(duplicate=True)).returncode, 0)
    def test_truncated_header(self):
        self.assertNotEqual(self.run_file(b'GGUF'+u32(3)).returncode, 0)
if __name__ == '__main__': unittest.main()
