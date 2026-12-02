package main
// Linux amd64 getpid: tests whether the declared generic intrinsic lowers.
extern "intrinsic" func __syscall0(int nr) int
func main() int {
    int pid = __syscall0(39)
    if pid <= 0 { return 1 }
    return 0
}
