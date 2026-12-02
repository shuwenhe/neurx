package neurx.inference.runtime.qwen35
import ("neurx.inference.runtime.model_manifest")

// Validates metadata and nonoverlap; archive.file_size is the parser's maximum
// tensor end, not an independently measured file size or a file identity.
func qwen35_archive_is_safe(safetensors_archive_manifest archive) bool {
    if !archive.valid || archive.data_start < 8 || len(archive.tensors) == 0 { return false }
    int i = 0
    for i < len(archive.tensors) {
        safetensors_tensor_manifest a = archive.tensors[i]
        int width = 0
        if a.dtype == "BF16" || a.dtype == "F16" { width = 2 }
        if a.dtype == "F32" { width = 4 }
        if a.name == "" || width == 0 || len(a.shape) == 0 || a.data_start < archive.data_start || a.data_end <= a.data_start || a.data_end > archive.file_size { return false }
        int elements = 1
        int j = 0
        for j < len(a.shape) {
            if a.shape[j] <= 0 || elements > 9223372036854775807 / a.shape[j] { return false }
            elements = elements * a.shape[j]
            j = j + 1
        }
        if elements > 9223372036854775807 / width || elements * width != a.byte_count || a.data_end - a.data_start != a.byte_count { return false }
        j = i + 1
        for j < len(archive.tensors) {
            safetensors_tensor_manifest b = archive.tensors[j]
            if a.name == b.name || (a.data_start < b.data_end && b.data_start < a.data_end) { return false }
            j = j + 1
        }
        i = i + 1
    }
    true
}
func qwen35_manifest_is_safe(hf_model_manifest model) bool {
    if !model.valid || len(model.archives) == 0 { return false }
    int count = 0
    int a = 0
    for a < len(model.archives) {
        if !qwen35_archive_is_safe(model.archives[a]) { return false }
        count = count + len(model.archives[a].tensors)
        int b = a + 1
        for b < len(model.archives) {
            int i = 0
            for i < len(model.archives[a].tensors) {
                int j = 0
                for j < len(model.archives[b].tensors) {
                    if model.archives[a].tensors[i].name == model.archives[b].tensors[j].name { return false }
                    j = j + 1
                }
                i = i + 1
            }
            b = b + 1
        }
        a = a + 1
    }
    count == model.tensor_count
}
