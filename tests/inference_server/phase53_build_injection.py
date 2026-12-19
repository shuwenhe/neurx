"""Build a separate test-only production gateway with reset failure injection enabled."""
import shlex, subprocess, sys
commands = subprocess.check_output(['make', '-n', 'build-openai-gateway'], text=True).replace('\\\n', ' ').splitlines()
lines = [line.strip() for line in commands if 'src/serving/native/openai_gateway.cpp' in line]
if len(lines) != 1: raise RuntimeError('unable to identify gateway build command')
args = shlex.split(lines[0])
if args[-2:] != ['-o', 'artifact/build/serving_native/neurx_serve']:
    raise RuntimeError('unexpected build output in gateway command')
subprocess.run(['cc', '-O2', '-std=c11', '-D_POSIX_C_SOURCE=200809L', '-Wall', '-Wextra', '-Werror', '-c', 'src/serving/native/serving_socket.c', '-o', 'artifact/build/serving_native/phase53_injection_socket.o'], check=True)
args = ['artifact/build/serving_native/phase53_injection_socket.o' if arg == 'artifact/build/serving_native/serving_socket.o' else arg for arg in args]
args.insert(1, '-DNEURX_TEST_FAILURE_INJECTION')
args[-1] = 'artifact/build/serving_native/neurx_serve_phase53_injection'
print(shlex.join(args), flush=True)
sys.exit(subprocess.call(args))
