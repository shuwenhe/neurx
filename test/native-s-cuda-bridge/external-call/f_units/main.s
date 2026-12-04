package main
extern "libc:bridge_test" func bridge_test(int value) int
func main() int { return bridge_test(17) }
