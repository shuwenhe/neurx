package neurx.inference.runtime.qwen35
import ("neurx.inference.runtime.model_manifest")

// A bounded pread-based archive descriptor. No mapping or file descriptor is
// retained. S values are copies: close revokes only the returned session value.
struct qwen35_weight_session {
    bool valid
    safetensors_archive_manifest archive
    string error
}
struct qwen35_weight_view {
    bool valid
    string name
    string path
    string dtype
    int[] shape
    int data_start
    int byte_count
}
struct qwen35_weight_read {
    bool ok
    int[] bytes
    string error
}
func qwen35_open_archive(string path) qwen35_weight_session {
    safetensors_archive_manifest archive = model_parse_archive(path)
    qwen35_weight_session { valid: archive.valid, archive: archive, error: archive.error_message }
}
func qwen35_close_session(qwen35_weight_session session) qwen35_weight_session {
    session.valid = false
    session.error = "session_closed"
    session
}
func qwen35_invalid_view() qwen35_weight_view {
    qwen35_weight_view { valid: false, name: "", path: "", dtype: "", shape: int[]{}, data_start: 0, byte_count: 0 }
}
func qwen35_find_weight(qwen35_weight_session session, string name) qwen35_weight_view {
    if !session.valid || name == "" { return qwen35_invalid_view() }
    int i = 0
    for i < len(session.archive.tensors) {
        safetensors_tensor_manifest t = session.archive.tensors[i]
        if t.name == name {
            return qwen35_weight_view { valid: true, name: name, path: session.archive.path, dtype: t.dtype, shape: t.shape, data_start: t.data_start, byte_count: t.byte_count }
        }
        i = i + 1
    }
    qwen35_invalid_view()
}
func qwen35_expert_view(qwen35_weight_session session, qwen35_weight_view parent, int expert) qwen35_weight_view {
    qwen35_weight_view source = qwen35_find_weight(session, parent.name)
    if !source.valid || !parent.valid || parent.path != source.path || parent.data_start != source.data_start || parent.byte_count != source.byte_count || len(source.shape) != 3 { return qwen35_invalid_view() }
    if expert < 0 || expert >= source.shape[0] || source.byte_count % source.shape[0] != 0 { return qwen35_invalid_view() }
    int size = source.byte_count / source.shape[0]
    qwen35_weight_view { valid: true, name: source.name, path: source.path, dtype: source.dtype, shape: int[]{source.shape[1], source.shape[2]}, data_start: source.data_start + expert * size, byte_count: size }
}
func qwen35_read_weight(qwen35_weight_session session, qwen35_weight_view view, int offset, int count) qwen35_weight_read {
    qwen35_weight_view source = qwen35_find_weight(session, view.name)
    if !session.valid || !view.valid || !source.valid || view.path != source.path || view.dtype != source.dtype {
        return qwen35_weight_read { ok: false, bytes: int[]{}, error: "invalid_session_or_view" }
    }
    if view.data_start < source.data_start || view.byte_count < 0 || view.data_start - source.data_start > source.byte_count || view.byte_count > source.byte_count - (view.data_start - source.data_start) {
        return qwen35_weight_read { ok: false, bytes: int[]{}, error: "invalid_view_range" }
    }
    if offset < 0 || count < 0 || offset > view.byte_count || count > view.byte_count - offset || count > 16777216 {
        return qwen35_weight_read { ok: false, bytes: int[]{}, error: "invalid_read_range" }
    }
    int[] bytes = __host_read_binary_file_range(view.path, view.data_start + offset, count)
    if len(bytes) != count { return qwen35_weight_read { ok: false, bytes: int[]{}, error: "short_read" } }
    qwen35_weight_read { ok: true, bytes: bytes, error: "" }
}
