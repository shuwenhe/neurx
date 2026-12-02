package main
func main() int {
    qwen35_layout layout = qwen35_make_layout(int[]{2, 3, 4}, "bf16")
    if !layout.valid || layout.elements != 24 || layout.bytes != 48 { return 1 }
    if len(layout.strides) != 3 || layout.strides[0] != 12 || layout.strides[1] != 4 || layout.strides[2] != 1 { return 2 }
    if qwen35_make_layout(int[]{2, 0}, "fp32").valid { return 3 }
    if qwen35_make_layout(int[]{2}, "unknown").valid { return 4 }
    if qwen35_make_layout(int[]{9223372036854775807, 2}, "bf16").valid { return 5 }
    qwen35_bf16_value one = qwen35_bf16_decode(128, 63)
    qwen35_bf16_value minus = qwen35_bf16_decode(0, 192)
    if !one.ok || one.value != 1.0 || !minus.ok || minus.value != -2.0 { return 6 }
    qwen35_bf16_value tiny = qwen35_bf16_decode(1, 0)
    if !tiny.ok || tiny.value <= 0.0 || tiny.value > 1.0e-39 { return 7 }
    if qwen35_bf16_decode(128, 127).ok || qwen35_bf16_decode(129, 127).ok { return 8 }
    if qwen35_bf16_decode(256, 0).ok { return 9 }
    qwen35_bf16_value fraction = qwen35_bf16_decode(64, 63)
    if !fraction.ok || fraction.value != 0.75 { return 10 }
    qwen35_layout fp32 = qwen35_make_layout(int[]{3, 5}, "fp32")
    if !fp32.valid || fp32.bytes != 60 || fp32.strides[0] != 5 { return 11 }
    if qwen35_make_layout(int[]{4611686018427387904}, "bf16").valid { return 12 }
    if qwen35_bf16_to_fp32_bits(16256) != 16256 * 65536 { return 13 }
    if qwen35_bf16_to_fp32_bits(32768) != 2147483648 { return 14 }
    if qwen35_fp32_bits_to_bf16(16256 * 65536 + 32768) != 16256 { return 15 }
    if qwen35_fp32_bits_to_bf16(16257 * 65536 + 32768) != 16258 { return 16 }
    if qwen35_fp32_bits_to_bf16(32639 * 65536 + 32768) != 32640 { return 17 }
    if qwen35_fp32_bits_to_bf16(32704 * 65536 + 1) != 32704 { return 18 }
    if qwen35_fp32_bits_to_bf16(32640 * 65536 + 1) != 32704 { return 19 }
    if qwen35_fp32_bits_to_bf16(32768 * 65536) != 32768 { return 20 }
    if qwen35_fp32_bits_to_bf16(32768) != 0 || qwen35_fp32_bits_to_bf16(32769) != 1 { return 21 }
    if qwen35_fp32_bits_to_bf16(-1) != -1 || qwen35_bf16_to_fp32_bits(65536) != -1 { return 22 }
    if qwen35_fp32_bits_to_bf16(32640 * 65536) != 32640 || qwen35_fp32_bits_to_bf16(65408 * 65536) != 65408 { return 24 }
    if qwen35_fp32_bits_to_bf16(32641 * 65536) != 32705 || qwen35_fp32_bits_to_bf16(65409 * 65536) != 65473 { return 25 }
    if qwen35_fp32_bits_to_bf16(127 * 65536 + 32767) != 127 || qwen35_fp32_bits_to_bf16(127 * 65536 + 32768) != 128 { return 26 }
    if qwen35_fp32_bits_to_bf16(32768 * 65536 + 32768) != 32768 || qwen35_fp32_bits_to_bf16(32768 * 65536 + 32769) != 32769 { return 27 }
    if qwen35_fp32_bits_to_bf16(65407 * 65536 + 32768) != 65408 { return 28 }
    int raw = 0
    for raw < 65536 {
        int exponent = (raw / 128) % 256
        int fraction = raw % 128
        int expected = raw
        if exponent == 255 && fraction != 0 && (fraction / 64) == 0 { expected = raw + 64 }
        if qwen35_fp32_bits_to_bf16(qwen35_bf16_to_fp32_bits(raw)) != expected { return 23 }
        raw = raw + 1
    }
    return 0
}
