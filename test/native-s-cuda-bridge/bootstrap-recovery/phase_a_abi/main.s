package main
extern "libc:alignment0" func alignment0() int
extern "libc:alignment7" func alignment7(int a,int b,int c,int d,int e,int f,int g) int
extern "libc:alignment8" func alignment8(int a,int b,int c,int d,int e,int f,int g,int h) int
func main() int {
    if alignment0() != 8 { return 1 }
    if alignment7(1,2,3,4,5,6,7) != 8 { return 2 }
    if alignment8(1,2,3,4,5,6,7,8) != 8 { return 3 }
    return 0
}
