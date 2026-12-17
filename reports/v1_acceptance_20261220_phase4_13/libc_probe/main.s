package main
extern "libc:abs" func foreign_abs(int value) int
func main() int {
    if foreign_abs(-42) != 42 { return 1 }
    return 0
}
