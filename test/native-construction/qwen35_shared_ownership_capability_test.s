package main
struct qwen35_shared_control { int active }
func qwen35_revoke(qwen35_shared_control* control) int {
    control.active = 0
    return 0
}
func main() int {
    qwen35_shared_control owner = qwen35_shared_control { active: 1 }
    qwen35_shared_control* first = &mut owner
    qwen35_shared_control* second = first
    if qwen35_revoke(first) != 0 { return 1 }
    if second.active != 0 { return 2 }
    return 0
}
