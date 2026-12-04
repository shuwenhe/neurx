#ifndef NEURX_NATIVE_S_CUDA_BRIDGE_H
#define NEURX_NATIVE_S_CUDA_BRIDGE_H
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif
enum { NEURX_CUDA_OK = 0, NEURX_CUDA_INVALID_ARGUMENT = 1, NEURX_CUDA_UNAVAILABLE = 2, NEURX_CUDA_FAILURE = 3 };
int neurx_cuda_init(void);
int neurx_cuda_vector_add(const float *a, const float *b, float *output, int64_t count);
int neurx_cuda_synchronize(void);
void neurx_cuda_shutdown(void);
#ifdef __cplusplus
}
#endif
#endif
