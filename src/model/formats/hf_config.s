package neurx.models.formats.hf_config
extern "intrinsic" func __host_slice(string text, int start, int end) string
extern "intrinsic" func __host_read_binary_file(string path) int[]
extern "intrinsic" func __std_byte_string(int value) string

// Convert byte (0-255) to single-character string
func byte_to_string(int b) string {
    if b == 0 { return __std_byte_string(0) }
    if b == 10 { return "\n" }
    if b == 13 { return "\r" }
    if b == 9 { return "\t" }
    if b >= 32 && b < 127 {
        if b == 32 { return " " }
        if b == 33 { return "!" }
        if b == 34 { return "\"" }
        if b == 35 { return "#" }
        if b == 36 { return "$" }
        if b == 37 { return "%" }
        if b == 38 { return "&" }
        if b == 39 { return "'" }
        if b == 40 { return "(" }
        if b == 41 { return ")" }
        if b == 42 { return "*" }
        if b == 43 { return "+" }
        if b == 44 { return "," }
        if b == 45 { return "-" }
        if b == 46 { return "." }
        if b == 47 { return "/" }
        if b >= 48 && b <= 57 { return __host_slice("0123456789", b - 48, b - 47) }
        if b == 58 { return ":" }
        if b == 59 { return ";" }
        if b == 60 { return "<" }
        if b == 61 { return "=" }
        if b == 62 { return ">" }
        if b == 63 { return "?" }
        if b == 64 { return "@" }
        if b >= 65 && b <= 90 { return __host_slice("ABCDEFGHIJKLMNOPQRSTUVWXYZ", b - 65, b - 64) }
        if b == 91 { return "[" }
        if b == 92 { return "\\" }
        if b == 93 { return "]" }
        if b == 94 { return "^" }
        if b == 95 { return "_" }
        if b == 96 { return "`" }
        if b >= 97 && b <= 122 { return __host_slice("abcdefghijklmnopqrstuvwxyz", b - 97, b - 96) }
        if b == 123 { return "{" }
        if b == 124 { return "|" }
        if b == 125 { return "}" }
        if b == 126 { return "~" }
    }
    // For non-ASCII, return placeholder
    "?"
}
struct hf_model_config {
    bool valid
    int hidden_size
    int intermediate_size
    int attention_heads
    int kv_heads
    int head_dim
    int layers
    int vocabulary_size
    int max_position_embeddings
    float rms_epsilon
    float rope_theta
    string rms_epsilon_text
    string rope_theta_text
    bool attention_bias
    bool mlp_bias
    bool tie_word_embeddings
    string error_code
}

func hf_json_find(string text, string pattern) int {
    int i = 0
    for i + len(pattern) <= len(text) {
        string substr = __host_slice(text, i, i + len(pattern))
        if substr == pattern { return i }
        i = i + 1
    }
    -1
}

func hf_json_number_start(string text, string key) int {
    int position = hf_json_find(text, "\"" + key + "\"")
    if position < 0 { return -1 }
    position = position + len(key) + 2
    for position < len(text) {
        string ch = __host_slice(text, position, position + 1)
        if ch != ":" { position = position + 1 } else { break }
    }
    position = position + 1
    for position < len(text) {
        string ch = __host_slice(text, position, position + 1)
        if ch == " " || ch == "\t" || ch == "\n" || ch == "\r" { position = position + 1 } else { break }
    }
    position
}

func hf_json_int(string text, string key, int fallback) int {
    int position = hf_json_number_start(text, key)
    if position < 0 || position >= len(text) { return fallback }
    int value = 0
    bool found = false
    for position < len(text) {
        string ch = __host_slice(text, position, position + 1)
        if ch >= "0" && ch <= "9" {
            found = true
            int digit = 0
            if ch == "0" { digit = 0 }
            else if ch == "1" { digit = 1 }
            else if ch == "2" { digit = 2 }
            else if ch == "3" { digit = 3 }
            else if ch == "4" { digit = 4 }
            else if ch == "5" { digit = 5 }
            else if ch == "6" { digit = 6 }
            else if ch == "7" { digit = 7 }
            else if ch == "8" { digit = 8 }
            else if ch == "9" { digit = 9 }
            value = value * 10 + digit
            position = position + 1
        } else { position = len(text) }
    }
    if !found { return fallback }
    value
}

func hf_json_float(string text, string key, float fallback) float {
    string literal = hf_json_number_text(text, key, "")
    if literal == "" { return fallback }
    int position = 0
    float sign = 1.0
    if __host_slice(literal, 0, 1) == "-" { sign = -1.0; position = 1 }
    else if __host_slice(literal, 0, 1) == "+" { position = 1 }
    float value = 0.0
    float scale = 0.0
    bool digits = false
    for position < len(literal) {
        string ch = __host_slice(literal, position, position + 1)
        if ch == "e" || ch == "E" { break }
        if ch == "." && scale == 0.0 { scale = 1.0 }
        else if ch >= "0" && ch <= "9" {
            int digit = 0
            if ch == "0" { digit = 0 }
            else if ch == "1" { digit = 1 }
            else if ch == "2" { digit = 2 }
            else if ch == "3" { digit = 3 }
            else if ch == "4" { digit = 4 }
            else if ch == "5" { digit = 5 }
            else if ch == "6" { digit = 6 }
            else if ch == "7" { digit = 7 }
            else if ch == "8" { digit = 8 }
            else if ch == "9" { digit = 9 }
            digits = true
            if scale == 0.0 { value = value * 10.0 + digit * 1.0 }
            else { scale = scale * 10.0; value = value + digit * 1.0 / scale }
        } else { return fallback }
        position = position + 1
    }
    if !digits { return fallback }
    if position < len(literal) {
        position = position + 1
        bool negative_exponent = false
        if position < len(literal) {
            string ch = __host_slice(literal, position, position + 1)
            if ch == "-" { negative_exponent = true; position = position + 1 }
            else if ch == "+" { position = position + 1 }
        }
        int exponent = 0
        bool exponent_digits = false
        for position < len(literal) {
            string ch_digit = __host_slice(literal, position, position + 1)
            int digit = 0
            if ch_digit == "0" { digit = 0 }
            else if ch_digit == "1" { digit = 1 }
            else if ch_digit == "2" { digit = 2 }
            else if ch_digit == "3" { digit = 3 }
            else if ch_digit == "4" { digit = 4 }
            else if ch_digit == "5" { digit = 5 }
            else if ch_digit == "6" { digit = 6 }
            else if ch_digit == "7" { digit = 7 }
            else if ch_digit == "8" { digit = 8 }
            else if ch_digit == "9" { digit = 9 }
            else { digit = -1 }
            if digit < 0 || digit > 9 || exponent > 308 { return fallback }
            exponent = exponent * 10 + digit
            exponent_digits = true
            position = position + 1
        }
        if !exponent_digits || exponent > 308 { return fallback }
        for exponent > 0 {
            if negative_exponent { value = value / 10.0 }
            else { value = value * 10.0 }
            exponent = exponent - 1
        }
    }
    sign * value
}

func hf_json_number_text(string text, string key, string fallback) string {
    int position = hf_json_number_start(text, key)
    if position < 0 || position >= len(text) { return fallback }
    string value = ""
    for position < len(text) {
        string ch = __host_slice(text, position, position + 1)
        bool is_valid = (ch >= "0" && ch <= "9")
        if !is_valid { is_valid = ch == "." }
        if !is_valid { is_valid = ch == "+" }
        if !is_valid { is_valid = ch == "-" }
        if !is_valid { is_valid = ch == "E" }
        if !is_valid { is_valid = ch == "e" }
        if is_valid {
            value = value + ch
            position = position + 1
        } else { position = len(text) }
    }
    if value == "" { return fallback }
    value
}

func hf_json_bool(string text, string key, bool fallback) bool {
    int position = hf_json_number_start(text, key)
    if position < 0 || position >= len(text) { return fallback }
    if position + 4 <= len(text) {
        string substr = __host_slice(text, position, position + 4)
        if substr == "true" { return true }
    }
    if position + 5 <= len(text) {
        string substr = __host_slice(text, position, position + 5)
        if substr == "false" { return false }
    }
    fallback
}

func hf_json_string(string text, string key, string fallback) string {
    int position = hf_json_number_start(text, key)
    if position < 0 || position >= len(text) || __host_slice(text, position, position + 1) != "\"" { return fallback }
    int start = position + 1
    string value = ""
    bool escaped = false
    for start < len(text) {
        string ch = __host_slice(text, start, start + 1)
        if escaped {
            value = value + ch
            escaped = false
        } else if ch == "\\" {
            escaped = true
        } else if ch == "\"" {
            return value
        } else {
            value = value + ch
        }
        start = start + 1
    }
    fallback
}

func hf_json_object(string text, string key) string {
    int position = hf_json_number_start(text, key)
    if position < 0 || position >= len(text) || __host_slice(text, position, position + 1) != "{" { return "" }
    int depth = 0
    bool in_string = false
    bool escaped = false
    int start = position
    for position < len(text) {
        string ch = __host_slice(text, position, position + 1)
        if in_string {
            if escaped { escaped = false }
            else if ch == "\\" { escaped = true }
            else if ch == "\"" { in_string = false }
        } else {
            if ch == "\"" { in_string = true }
            else if ch == "{" { depth = depth + 1 }
            else if ch == "}" {
                depth = depth - 1
                if depth == 0 { return __host_slice(text, start, position + 1) }
            }
        }
        position = position + 1
    }
    ""
}

func invalid_hf_config(string code) hf_model_config {
    hf_model_config { valid: false, hidden_size: 0, intermediate_size: 0, attention_heads: 0, kv_heads: 0, head_dim: 0, layers: 0, vocabulary_size: 0, max_position_embeddings: 0, rms_epsilon: 0.00001, rope_theta: 10000.0, rms_epsilon_text: "0.00001", rope_theta_text: "10000.0", attention_bias: false, mlp_bias: false, tie_word_embeddings: false, error_code: code }
}

func parse_hf_config(string text) hf_model_config {
    string source = text
    string model_type = hf_json_string(text, "model_type", "")
    if model_type == "qwen3_5_moe" {
        string text_config = hf_json_object(text, "text_config")
        if text_config == "" { return invalid_hf_config("missing_text_config") }
        source = text_config
    }
    int hidden = hf_json_int(source, "hidden_size", 0)
    int intermediate = hf_json_int(source, "intermediate_size", 0)
    if intermediate <= 0 { intermediate = hf_json_int(source, "moe_intermediate_size", 0) }
    int heads = hf_json_int(source, "num_attention_heads", 0)
    int kv_heads = hf_json_int(source, "num_key_value_heads", heads)
    int layers = hf_json_int(source, "num_hidden_layers", 0)
    int vocabulary = hf_json_int(source, "vocab_size", 0)
    int context = hf_json_int(source, "max_position_embeddings", 0)
    int model_type_start = hf_json_number_start(source, "model_type")
    bool qwen_attention_bias = false
    if model_type_start >= 0 && model_type_start + 7 <= len(source) {
        qwen_attention_bias = __host_slice(source, model_type_start, model_type_start + 7) == "\"qwen2\""
    }
    if hidden <= 0 || intermediate <= 0 || heads <= 0 || kv_heads <= 0 || layers <= 0 || vocabulary <= 0 || context <= 0 { return invalid_hf_config("invalid_hf_config") }
    if hidden % heads != 0 || heads % kv_heads != 0 { return invalid_hf_config("unsupported_head_layout") }
    hf_model_config {
        valid: true,
        hidden_size: hidden,
        intermediate_size: intermediate,
        attention_heads: heads,
        kv_heads: kv_heads,
        head_dim: hidden / heads,
        layers: layers,
        vocabulary_size: vocabulary,
        max_position_embeddings: context,
        rms_epsilon: hf_json_float(source, "rms_norm_eps", 0.00001),
        rope_theta: hf_json_float(source, "rope_theta", 10000.0),
        rms_epsilon_text: hf_json_number_text(source, "rms_norm_eps", "0.00001"),
        rope_theta_text: hf_json_number_text(source, "rope_theta", "10000.0"),
        attention_bias: hf_json_bool(source, "attention_bias", qwen_attention_bias),
        mlp_bias: hf_json_bool(source, "mlp_bias", false),
        tie_word_embeddings: hf_json_bool(source, "tie_word_embeddings", hf_json_bool(text, "tie_word_embeddings", false)),
        error_code: "",
    }
}

func load_hf_config(string model_dir) hf_model_config {
    bytes := __host_read_binary_file(model_dir + "/config.json")
    if len(bytes) == 0 { return invalid_hf_config("config_not_found") }
    content := ""
    i := 0
    for i < len(bytes) { content = content + byte_to_string(bytes[i]); i = i + 1 }
    parse_hf_config(content)
}
