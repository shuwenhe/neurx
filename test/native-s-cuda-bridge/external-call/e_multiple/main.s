package main
extern "libc:bridge_test_add" func bridge_test_add(&float a, &float b, &mut float output, int64 count) int
func main() int { float x = 1.0; float y = 2.0; float z = 0.0; return bridge_test_add(&x, &y, &mut z, 1 as int64) }
