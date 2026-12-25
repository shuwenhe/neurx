import math, pathlib, struct, subprocess, sys
model = pathlib.Path(sys.argv[1])
# Independently located by the baseline directory inspection; one Q4_K embedding block.
with model.open('rb') as f:
    f.seek(((9475016 + 31) // 32) * 32 + 260206592)
    b = f.read(144)
assert len(b) == 144
d, m = struct.unpack_from('<ee', b)
s = b[4:16]
expected=[]
for g in range(8):
    if g < 4: scale, minimum = s[g] % 64, s[g+4] % 64
    else: scale, minimum = (s[g+4] % 16) + 16*(s[g-4]//64), (s[g+4]//16) + 16*(s[g]//64)
    for j in range(32):
        code=b[16+(g//2)*32+j]
        code=code//16 if g%2 else code%16
        expected.append(d*scale*code - m*minimum)
r=subprocess.run(['/tmp/neurx_glm47_q4k_real',str(model)],capture_output=True,text=True,check=True)
actual=[float(v) for v in r.stdout.splitlines()]
assert len(actual)==len(expected)==256
error=max(abs(a-b) for a,b in zip(actual,expected))
assert error < 1e-6, error
print(f'PASS first embedding block: 256 values, maximum absolute error {error:.9g}')
