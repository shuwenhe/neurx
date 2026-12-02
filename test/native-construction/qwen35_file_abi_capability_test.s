package main
// Compiler capability probe only. This external function has no implementation.
extern "libc:qwen_file_open_readonly" func qwen_file_open_readonly(string path) int
func main() int {
    int fd = qwen_file_open_readonly("/dev/null")
    if fd < 0 { return 1 }
    return 0
}
