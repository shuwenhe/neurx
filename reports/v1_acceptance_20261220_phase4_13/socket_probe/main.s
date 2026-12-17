package main
extern "intrinsic" func __sys_socket(int domain, int kind, int protocol) int
extern "intrinsic" func __sys_close(int fd) int
func main() int {
    fd := __sys_socket(1, 1, 0)
    if fd < 0 { return 1 }
    if __sys_close(fd) != 0 { return 2 }
    return 0
}
