package main
import ("neurx.inference.runtime.qwen35")
extern "intrinsic" func __host_write_binary_file(string path, int[] data)
extern "intrinsic" func __host_rename_file(string from, string to) int
func main() int {
    string path = "__FIXTURE__"
    qwen35_weight_session before = qwen35_open_archive(path)
    if !before.valid { return 1 }
    qwen35_weight_view view = qwen35_find_weight(before, "weight")
    if !view.valid || view.byte_count != 4 { return 2 }
    int[] original = __host_read_binary_file_range(path, 0, view.data_start + view.byte_count)
    if len(original) != view.data_start + view.byte_count { return 3 }
    __host_write_binary_file(path, int[]{120})
    if qwen35_read_weight(before, view, 0, 4).ok { return 5 }
    __host_write_binary_file(path, original)
    qwen35_weight_session restored = qwen35_open_archive(path)
    if !restored.valid { return 6 }
    qwen35_weight_view restored_view = qwen35_find_weight(restored, "weight")
    original[view.data_start] = 0
    __host_write_binary_file(path, original)
    int failures = 0
    if qwen35_read_weight(restored, restored_view, 0, 4).ok { failures = failures + 2 }
    __host_write_binary_file(path, original)
    qwen35_weight_session before_replace = qwen35_open_archive(path)
    qwen35_weight_view replace_view = qwen35_find_weight(before_replace, "weight")
    int[] replacement = original
    replacement[view.data_start] = 1
    __host_write_binary_file(path + ".new", replacement)
    int renamed = __host_rename_file(path + ".new", path)
    if renamed < 0 { return 7 }
    if qwen35_read_weight(before_replace, replace_view, 0, 4).ok { failures = failures + 4 }
    qwen35_weight_session before_growth = qwen35_open_archive(path)
    qwen35_weight_view growth_view = qwen35_find_weight(before_growth, "weight")
    replacement = append(replacement, 1)
    __host_write_binary_file(path, replacement)
    if qwen35_read_weight(before_growth, growth_view, 0, 4).ok { failures = failures + 8 }
    __host_write_binary_file(path, original)
    qwen35_weight_session before_missing = qwen35_open_archive(path)
    qwen35_weight_view missing_view = qwen35_find_weight(before_missing, "weight")
    int moved = __host_rename_file(path, path + ".gone")
    if moved < 0 { return 32 }
    if qwen35_read_weight(before_missing, missing_view, 0, 4).ok { failures = failures + 16 }
    return failures
}
