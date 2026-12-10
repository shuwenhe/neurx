package main
extern "libc:add" func add(int a, int b) int
extern "libc:multiply" func multiply(int a, int b) int
func main() int {
    if add(7, 5) != 12 { return 1 }
    if multiply(7, 5) != 35 { return 2 }
    return 0
}
