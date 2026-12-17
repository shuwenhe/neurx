package main
extern "intrinsic" func __host_write_text_file(string path, string content) int
extern "intrinsic" func __host_read_to_string(string path) string
func main() int {
    if __host_write_text_file("/tmp/neurx-phase413-file-probe", "phase413") != 0 { return 1 }
    if __host_read_to_string("/tmp/neurx-phase413-file-probe") != "phase413" { return 2 }
    return 0
}
