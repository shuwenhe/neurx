package main
extern "libc:bridge_zero" func foreign_zero() int
extern "libc:bridge_negative" func foreign_negative(int x) int
extern "libc:bridge_sum7" func foreign_sum7(int a, int b, int c, int d, int e, int f, int g) int
extern "libc:bridge_unused" func foreign_unused() int
func main() int {
    if foreign_zero() != 13 { return 1 }
    if foreign_negative(7) != -7 { return 2 }
    if foreign_sum7(1,2,3,4,5,6,7) != 28 { return 3 }
    return 0
}
