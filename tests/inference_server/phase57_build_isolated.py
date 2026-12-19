#!/usr/bin/env python3
"""Build the gateway in a caller-owned directory without overwriting existing binaries."""
import pathlib, shlex, subprocess, sys
root = pathlib.Path(__file__).resolve().parents[2]
out = pathlib.Path(sys.argv[1]).resolve()
out.mkdir(parents=True, exist_ok=True)
lines = subprocess.check_output(['make', '-n', 'build-openai-gateway'], cwd=root, text=True).replace('\\\n', ' ').splitlines()
commands = [shlex.split(line.strip()) for line in lines if 'src/serving/native/openai_gateway.cpp' in line]
if len(commands) != 1:
    raise RuntimeError('gateway build command not uniquely identified')
args = commands[0]
if args[-2:] != ['-o', 'artifact/build/serving_native/neurx_serve']:
    raise RuntimeError('unexpected gateway output')
socket_obj = str(out / 'serving_socket.o')
socket_cmd = ['cc','-O2','-std=c11','-D_POSIX_C_SOURCE=200809L','-Wall','-Wextra','-Werror','-c','src/serving/native/serving_socket.c','-o',socket_obj]
args = [socket_obj if a == 'artifact/build/serving_native/serving_socket.o' else a for a in args]
args[-1] = str(out / 'neurx_serve')
for cmd in (socket_cmd, args):
    print(shlex.join(cmd), flush=True)
    subprocess.run(cmd, cwd=root, check=True)
