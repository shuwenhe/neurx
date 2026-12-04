#include "bridge.h"
#include <dlfcn.h>
#include <cstdio>
int main(int argc, char** argv) {
  if (argc != 2) return 1;
  void* lib = dlopen(argv[1], RTLD_NOW | RTLD_LOCAL);
  if (!lib) { std::fprintf(stderr, "%s\n", dlerror()); return 2; }
  auto init = reinterpret_cast<int(*)()>(dlsym(lib, "neurx_cuda_init"));
  auto add = reinterpret_cast<int(*)(const float*,const float*,float*,int64_t)>(dlsym(lib, "neurx_cuda_vector_add"));
  auto close = reinterpret_cast<void(*)()>(dlsym(lib, "neurx_cuda_shutdown"));
  if (!init || !add || !close) { dlclose(lib); return 3; }
  float a=1.25f,b=2.5f,c=0;
  int result = init();
  if (!result) result = add(&a,&b,&c,1);
  close(); dlclose(lib);
  if (result || c != 3.75f) return 4;
  std::puts("dlopen CUDA: PASS"); return 0;
}
