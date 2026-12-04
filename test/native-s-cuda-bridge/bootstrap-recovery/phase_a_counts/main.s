package main
extern "libc:bridge_two" func two(int a, int b) int
extern "libc:bridge_three" func three(int a, int b, int c) int
extern "libc:bridge_four" func four(int a, int b, int c, int d) int
extern "libc:bridge_five" func five(int a, int b, int c, int d, int e) int
func main() int {
    if two(1,2) != 21 { return 1 }
    if three(1,2,3) != 321 { return 2 }
    if four(1,2,3,4) != 4321 { return 3 }
    if five(1,2,3,4,5) != 54321 { return 4 }
    return 0
}
