#!/usr/bin/env bash
set -euo pipefail
root=$(CDPATH= cd -- "$(dirname -- "$0")/../../../.." && pwd)
out="$root/artifact/build/native_s_cuda_bridge/phase_a/isolate"
mkdir -p "$out"
python3 "$root/test/native-s-cuda-bridge/external-call/phase_a/isolate.py" "$out/main.s"
(cd "$out" && /app/shuwen/s/bin/s build main.s -o generator && ./generator > emitted.s)
{ printf '.text\n.globl s_native_entry\n.type s_native_entry,@function\ns_native_entry:\n pushq %%rbp\n movq %%rsp,%%rbp\n subq $16,%%rsp\n movq $7,-8(%%rbp)\n'; cat "$out/emitted.s"; printf ' movq -16(%%rbp),%%rax\n leave\n ret\n.section .note.GNU-stack,"",@progbits\n'; } > "$out/wrapped.s"
as --64 -o "$out/wrapped.o" "$out/wrapped.s"
readelf -Ws "$out/wrapped.o" | grep -E 'UND +bridge_negative$'
readelf -r "$out/wrapped.o" | grep -E 'R_X86_64_PLT32.*bridge_negative'
cat > "$out/host.c" <<'C'
int bridge_negative(int x) { return -x; }
extern long s_native_entry(void);
int main(void) { return s_native_entry() == -7 ? 0 : 1; }
C
cc -no-pie "$out/host.c" "$out/wrapped.o" -o "$out/wrapped_test"
"$out/wrapped_test"
echo 'PASS isolated native S generator and ELF call; not a full compiler test'
out7="$root/artifact/build/native_s_cuda_bridge/phase_a/isolate7"
mkdir -p "$out7"
python3 "$root/test/native-s-cuda-bridge/external-call/phase_a/isolate.py" "$out7/main.s" isolate7_driver.s
(cd "$out7" && /app/shuwen/s/bin/s build main.s -o generator && ./generator > emitted.s)
{
  printf '.text\n.globl s_native_entry\n.type s_native_entry,@function\ns_native_entry:\n pushq %%rbp\n movq %%rsp,%%rbp\n subq $64,%%rsp\n'
  for i in $(seq 1 7); do printf ' movq $%s,-%s(%%rbp)\n' "$i" "$((i*8))"; done
  cat "$out7/emitted.s"
  printf ' movq -64(%%rbp),%%rax\n leave\n ret\n.section .note.GNU-stack,"",@progbits\n'
} > "$out7/wrapped.s"
as --64 -o "$out7/wrapped.o" "$out7/wrapped.s"
cat > "$out7/host.c" <<'C'
int bridge_sum7(int a,int b,int c,int d,int e,int f,int g){return a+b+c+d+e+f+g;}
extern long s_native_entry(void);
int main(void){return s_native_entry()==28?0:1;}
C
cc -no-pie "$out7/host.c" "$out7/wrapped.o" -o "$out7/test"
"$out7/test"
echo 'PASS isolated seventh stack argument'
