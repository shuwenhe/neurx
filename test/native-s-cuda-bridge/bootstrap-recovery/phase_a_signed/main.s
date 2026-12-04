package main
extern "libc:bridge_identity" func identity(int x) int
extern "libc:bridge_edges8" func edges8(int a, int b, int c, int d, int e, int f, int g, int h) int
func main() int {
    if identity(-1) != -1 { return 1 }
    if identity(-2147483648) != -2147483648 { return 2 }
    if identity(2147483647) != 2147483647 { return 3 }
    if edges8(-1,-2,-3,-4,-5,-6,-2147483648,2147483647) != 42 { return 4 }
    return 0
}
