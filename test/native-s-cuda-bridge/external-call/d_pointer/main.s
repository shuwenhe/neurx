package main
extern "libc:bridge_test_pointer" func bridge_test_pointer(&float data) int
func main() int { float x = 1.0; return bridge_test_pointer(&x) }
