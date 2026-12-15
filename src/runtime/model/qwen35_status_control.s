package neurx.runtime.model.qwen35_status_control

// Advance a monotonic counter after a committed session or request event.
// Operations 1 and 2 denote successful commits; observations leave it intact.
func main(int operation, int current) int {
    if operation == 1 || operation == 2 { return current + 1 }
    current
}
