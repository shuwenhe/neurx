package main
extern "libc:labs" func wide_abs(i64 value) i64
func main() int {
    i64 value = -1099511627776
    if wide_abs(value) != 1099511627776 { return 1 }
    return 0
}
