#include "bridge.h"
#include <cmath>
#include <cstdio>
#include <cstring>
#include <vector>
#include <cstdint>
#include <limits>

#define CHECK(x) do { if (!(x)) { std::fprintf(stderr, "FAIL line %d: %s\n", __LINE__, #x); return 1; } } while (0)
int main(int argc, char** argv) {
  if (argc == 2 && std::strcmp(argv[1], "unavailable") == 0) {
    CHECK(neurx_cuda_init() == NEURX_CUDA_UNAVAILABLE);
    std::puts("unavailable: PASS"); return 0;
  }
  neurx_cuda_shutdown();
  CHECK(neurx_cuda_init() == NEURX_CUDA_OK);
  CHECK(neurx_cuda_init() == NEURX_CUDA_OK);
  CHECK(neurx_cuda_vector_add(nullptr, nullptr, nullptr, 0) == NEURX_CUDA_OK);
  CHECK(neurx_cuda_vector_add(nullptr, nullptr, nullptr, -1) == NEURX_CUDA_INVALID_ARGUMENT);
  CHECK(neurx_cuda_vector_add(nullptr, nullptr, nullptr, 1) == NEURX_CUDA_INVALID_ARGUMENT);
  float x=1, y=2, out=0;
  CHECK(neurx_cuda_vector_add(&x, &y, &out, std::numeric_limits<int64_t>::max()) == NEURX_CUDA_INVALID_ARGUMENT);
  double max_error = 0;
  for (int n : {1, 7, 262147}) {
    std::vector<float> a(n), b(n), c(n);
    for (int i=0; i<n; ++i) { a[i]=float((i%101)-50)*0.25f; b[i]=float(i%17)*0.125f; }
    for (int iteration=0; iteration<3; ++iteration) {
      CHECK(neurx_cuda_vector_add(a.data(), b.data(), c.data(), n) == NEURX_CUDA_OK);
      CHECK(neurx_cuda_synchronize() == NEURX_CUDA_OK);
      for (int i=0; i<n; ++i) { double error=std::abs(double(c[i])-double(a[i]+b[i])); if(error>max_error) max_error=error; CHECK(error==0); }
    }
  }
  neurx_cuda_shutdown(); neurx_cuda_shutdown();
  CHECK(neurx_cuda_init() == NEURX_CUDA_OK);
  CHECK(neurx_cuda_vector_add(&x, &y, &out, 1) == NEURX_CUDA_OK && out == 3);
  neurx_cuda_shutdown();
  std::printf("PASS max_abs_error=%.9g\n", max_error);
  return 0;
}
