package main
import ("neurx.inference.runtime.qwen35")
func main() int {
    safetensors_tensor_manifest a = safetensors_tensor_manifest { name: "a", dtype: "BF16", shape: int[]{4}, data_start: 16, data_end: 24, byte_count: 8 }
    safetensors_tensor_manifest b = safetensors_tensor_manifest { name: "b", dtype: "BF16", shape: int[]{4}, data_start: 24, data_end: 32, byte_count: 8 }
    safetensors_archive_manifest shard = safetensors_archive_manifest { path: "fixture", file_size: 32, header_size: 8, data_start: 16, tensors: safetensors_tensor_manifest[]{a,b}, valid: true, error_message: "" }
    if !qwen35_archive_is_safe(shard) { return 1 }
    b.data_start = 23; b.data_end = 31
    shard.tensors = safetensors_tensor_manifest[]{a,b}
    if qwen35_archive_is_safe(shard) { return 2 }
    b.data_start = 24; b.data_end = 32; b.name = "a"
    shard.tensors = safetensors_tensor_manifest[]{a,b}
    if qwen35_archive_is_safe(shard) { return 3 }
    b.name = "b"; b.shape = int[]{9223372036854775807, 2}
    shard.tensors = safetensors_tensor_manifest[]{a,b}
    if qwen35_archive_is_safe(shard) { return 4 }
    hf_model_manifest model = load_hf_model_manifest("/app/shuwen/model/Qwen3.6-35B-A3B")
    if !model.valid || len(model.archives) != 26 || model.tensor_count != 1045 { return 5 }
    if !qwen35_manifest_is_safe(model) { return 6 }
    int archive_index = 0
    int text_tensors = 0
    for archive_index < len(model.archives) {
        int index = 0
        for index < len(model.archives[archive_index].tensors) {
            safetensors_tensor_manifest tensor = model.archives[archive_index].tensors[index]
            if tensor.dtype != "BF16" { return 7 }
            if model_find(tensor.name, "model.language_model.", 0) == 0 || tensor.name == "lm_head.weight" { text_tensors = text_tensors + 1 }
            index = index + 1
        }
        archive_index = archive_index + 1
    }
    if text_tensors != 693 { return 8 }
    return 0
}
