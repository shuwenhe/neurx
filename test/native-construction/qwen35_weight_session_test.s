package main
import ("neurx.inference.runtime.qwen35")
func main() int {
    qwen35_weight_session session = qwen35_open_archive("/app/shuwen/model/Qwen3.6-35B-A3B/model-00002-of-00026.safetensors")
    if !session.valid { return 1 }
    qwen35_weight_view router = qwen35_find_weight(session, "model.language_model.layers.0.mlp.gate.weight")
    if !router.valid || router.dtype != "BF16" || router.byte_count != 1048576 { return 2 }
    if len(router.shape) != 2 || router.shape[0] != 256 || router.shape[1] != 2048 { return 3 }
    qwen35_weight_read bytes = qwen35_read_weight(session, router, 0, 16)
    if !bytes.ok || len(bytes.bytes) != 16 { return 4 }
    if router.data_start != 537242448 || bytes.bytes[0] != 179 || bytes.bytes[1] != 59 || bytes.bytes[7] != 60 { return 10 }
    if qwen35_read_weight(session, router, router.byte_count, 1).ok { return 5 }
    if qwen35_read_weight(session, router, -1, 1).ok { return 6 }
    if qwen35_find_weight(session, "not_present").valid { return 7 }
    qwen35_weight_session closed = qwen35_close_session(session)
    if qwen35_read_weight(closed, router, 0, 1).ok { return 8 }
    if !qwen35_read_weight(session, router, 0, 1).ok { return 9 }
    qwen35_weight_session experts = qwen35_open_archive("/app/shuwen/model/Qwen3.6-35B-A3B/model-00001-of-00026.safetensors")
    if !experts.valid { return 11 }
    qwen35_weight_view fused = qwen35_find_weight(experts, "model.language_model.layers.0.mlp.experts.gate_up_proj")
    qwen35_weight_view first = qwen35_expert_view(experts, fused, 0)
    qwen35_weight_view last = qwen35_expert_view(experts, fused, 255)
    if !first.valid || !last.valid || first.byte_count != 4194304 || len(first.shape) != 2 || first.shape[0] != 1024 || first.shape[1] != 2048 { return 12 }
    if last.data_start != first.data_start + 255 * first.byte_count { return 13 }
    if first.data_start != 1084230432 || last.data_start != 2153777952 { return 25 }
    qwen35_weight_read first_bytes = qwen35_read_weight(experts, first, 0, 8)
    qwen35_weight_read expert255_bytes = qwen35_read_weight(experts, last, 0, 8)
    if !first_bytes.ok || len(first_bytes.bytes) != 8 || first_bytes.bytes[0] != 132 || first_bytes.bytes[7] != 60 { return 26 }
    if !expert255_bytes.ok || len(expert255_bytes.bytes) != 8 || expert255_bytes.bytes[0] != 85 || expert255_bytes.bytes[7] != 186 { return 27 }
    if qwen35_expert_view(experts, fused, -1).valid || qwen35_expert_view(experts, fused, 256).valid { return 14 }
    if qwen35_read_weight(session, first, 0, 1).ok { return 15 }
    if !qwen35_read_weight(experts, last, last.byte_count - 1, 1).ok { return 16 }
    if qwen35_read_weight(experts, fused, 0, 16777217).ok { return 17 }
    qwen35_weight_view forged = first
    forged.data_start = fused.data_start + fused.byte_count
    if qwen35_read_weight(experts, forged, 0, 1).ok { return 18 }
    if qwen35_expert_view(experts, first, 0).valid { return 19 }
    qwen35_weight_session last_shard = qwen35_open_archive("/app/shuwen/model/Qwen3.6-35B-A3B/model-00026-of-00026.safetensors")
    if !last_shard.valid { return 20 }
    qwen35_weight_view last_router = qwen35_find_weight(last_shard, "model.language_model.layers.39.mlp.gate.weight")
    if !last_router.valid || last_router.dtype != "BF16" || last_router.data_start != 1553997840 || last_router.byte_count != 1048576 || last_router.shape[0] != 256 || last_router.shape[1] != 2048 { return 21 }
    qwen35_weight_read last_router_bytes = qwen35_read_weight(last_shard, last_router, 0, 8)
    if !last_router_bytes.ok || last_router_bytes.bytes[0] != 155 || last_router_bytes.bytes[7] != 58 { return 22 }
    qwen35_weight_view down = qwen35_find_weight(last_shard, "model.language_model.layers.39.mlp.experts.down_proj")
    qwen35_weight_view last_down = qwen35_expert_view(last_shard, down, 255)
    if !last_down.valid || last_down.data_start != 1551900688 || last_down.byte_count != 2097152 || last_down.shape[0] != 2048 || last_down.shape[1] != 512 { return 23 }
    qwen35_weight_read last_down_bytes = qwen35_read_weight(last_shard, last_down, 0, 8)
    if !last_down_bytes.ok || last_down_bytes.bytes[0] != 166 || last_down_bytes.bytes[7] != 187 { return 24 }
    return 0
}
