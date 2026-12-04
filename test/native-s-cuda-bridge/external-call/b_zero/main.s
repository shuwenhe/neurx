package main
extern "libc:bridge_test_zero" func bridge_test_zero() int
func main() int { return bridge_test_zero() }
