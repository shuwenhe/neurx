package main
extern "libc:neurx_cuda_init" func neurx_cuda_init() int
extern "libc:neurx_cuda_synchronize" func neurx_cuda_synchronize() int
func main() int {
    int result = neurx_cuda_init()
    if result != 0 { return result }
    result = neurx_cuda_synchronize()
    return result
}
