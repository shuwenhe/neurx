package main
import ("neurx.inference.runtime.qwen35")
func main() int {
    qwen35_layout layout = qwen35_make_layout(int[]{2, 3}, "bf16")
    if !layout.valid || layout.bytes != 12 || layout.strides[0] != 3 { return 1 }
    if qwen35_fp32_bits_to_bf16(16257 * 65536 + 32768) != 16258 { return 2 }
    return 0
}
