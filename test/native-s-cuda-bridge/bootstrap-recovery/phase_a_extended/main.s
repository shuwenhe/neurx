package main
extern "libc:bridge_min" func ext_min() int
extern "libc:bridge_max" func ext_max() int
extern "libc:bridge_sum6" func ext_sum6(int a, int b, int c, int d, int e, int f) int
extern "libc:bridge_sum8" func ext_sum8(int a, int b, int c, int d, int e, int f, int g, int h) int
func local(int v) int { return v + 3 }
func main() int {
    if ext_min() != -2147483648 { return 1 }
    if ext_max() != 2147483647 { return 2 }
    if ext_sum6(1,2,3,4,5,6) != 21 { return 3 }
    if ext_sum8(1,2,3,4,5,6,7,8) != 36 { return 4 }
    if local(7) != 10 { return 5 }
    return 0
}
