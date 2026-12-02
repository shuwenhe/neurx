package neurx.inference.runtime.qwen35

// Contiguous tensor layout. Strides are in elements; bytes describe the exact
// storage span. This does not own a host mapping or device allocation.
struct qwen35_layout {
    int[] shape
    int[] strides
    string dtype
    int elements
    int bytes
    bool valid
    string error
}

func qwen35_invalid_layout(string dtype, string reason) qwen35_layout {
    qwen35_layout { shape: int[]{}, strides: int[]{}, dtype: dtype, elements: 0, bytes: 0, valid: false, error: reason }
}

func qwen35_make_layout(int[] shape, string dtype) qwen35_layout {
    int width = 0
    if dtype == "bf16" { width = 2 }
    if dtype == "fp32" { width = 4 }
    if width == 0 { return qwen35_invalid_layout(dtype, "unsupported_dtype") }
    if len(shape) == 0 { return qwen35_invalid_layout(dtype, "empty_shape") }
    int limit = 9223372036854775807
    int count = 1
    int i = 0
    for i < len(shape) {
        if shape[i] <= 0 { return qwen35_invalid_layout(dtype, "invalid_dimension") }
        if count > limit / shape[i] { return qwen35_invalid_layout(dtype, "element_count_overflow") }
        count = count * shape[i]
        i = i + 1
    }
    if count > limit / width { return qwen35_invalid_layout(dtype, "byte_count_overflow") }
    int[] strides = make(int[], len(shape))
    int stride = 1
    i = len(shape) - 1
    for i >= 0 {
        strides[i] = stride
        stride = stride * shape[i]
        i = i - 1
    }
    qwen35_layout { shape: shape, strides: strides, dtype: dtype, elements: count, bytes: count * width, valid: true, error: "" }
}

struct qwen35_bf16_value {
    bool ok
    float value
    string error
}

// Decodes finite little-endian BF16 bytes without expanding whole tensors.
// NaN and infinity are rejected until the S ABI has a validated representation.
func qwen35_bf16_decode(int low, int high) qwen35_bf16_value {
    if low < 0 || low > 255 || high < 0 || high > 255 {
        return qwen35_bf16_value { ok: false, value: 0.0, error: "invalid_byte" }
    }
    int bits = low + high * 256
    int sign = bits / 32768
    int magnitude = bits - sign * 32768
    int exponent = magnitude / 128
    int fraction = magnitude - exponent * 128
    if exponent == 255 { return qwen35_bf16_value { ok: false, value: 0.0, error: "nonfinite_bf16" } }
    if exponent == 0 && fraction == 0 { return qwen35_bf16_value { ok: true, value: 0.0, error: "" } }
    float value = 1.0 + (fraction * 1.0) / 128.0
    int power = exponent - 127
    if exponent == 0 {
        value = (fraction * 1.0) / 128.0
        power = -126
    }
    for power > 0 { value = value * 2.0; power = power - 1 }
    for power < 0 { value = value * 0.5; power = power + 1 }
    if sign == 1 { value = 0.0 - value }
    qwen35_bf16_value { ok: true, value: value, error: "" }
}

// Raw IEEE bit-pattern conversions. These interfaces preserve signed zero and
// infinities. NaNs are quieted while preserving sign and available payload.
func qwen35_bf16_to_fp32_bits(int bits) int {
    if bits < 0 || bits > 65535 { return -1 }
    bits * 65536
}

func qwen35_fp32_bits_to_bf16(int bits) int {
    if bits < 0 || bits > 4294967295 { return -1 }
    int upper = bits / 65536
    int lower = bits % 65536
    int exponent = (upper / 128) % 256
    int fraction = upper % 128
    if exponent == 255 && (fraction != 0 || lower != 0) {
        if fraction < 64 { return upper + 64 }
        return upper
    }
    if lower > 32768 || (lower == 32768 && upper % 2 == 1) { return upper + 1 }
    upper
}
