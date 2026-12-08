#include "../../backend/platform/cuda/qwen35_vision_patch.h"
#include "../../src/runtime/model/qwen35_vision_binding.h"
#include <cmath>
#include <cstdint>
#include <cstring>
#include <iostream>
#include <stdexcept>
#include <vector>
using neurx::runtime::model::TensorSlice;
std::vector<float> read(const TensorSlice& slice) {
  if (slice.dtype() != "BF16" || slice.size() % 2) throw std::runtime_error("invalid BF16 slice");
  std::vector<uint16_t> raw(slice.size()/2); slice.copy(0,raw.data(),slice.size());
  std::vector<float> values(raw.size());
  for (size_t i=0;i<raw.size();++i) { uint32_t bits=uint32_t(raw[i])<<16; std::memcpy(&values[i],&bits,4); }
  return values;
}
int main(int argc,char** argv) {
  if (argc!=2) return 2;
  auto binding=neurx::runtime::model::Qwen35VisionBinding::open(argv[1]);
  auto weights=read(binding.tensor("patch_embed.proj.weight"));
  auto bias=read(binding.tensor("patch_embed.proj.bias"));
  int hidden=int(binding.config().hidden_size); int width=int(weights.size()/hidden);
  std::vector<float> pixels(width);
  for (int i=0;i<width;++i) pixels[i]=(i%2==0 ? 0.25f : -0.5f);
  auto gpu=neurx::cuda::hybrid::qwen35_vision_patch_embed(pixels,weights,bias,width,hidden);
  double max_error=0;
  for(int i=0;i<hidden;++i) {
    double sum=bias[i]; for(int j=0;j<width;++j) sum+=double(pixels[j])*weights[size_t(i)*width+j];
    max_error=std::max(max_error,std::abs(double(gpu[i])-sum));
    if (std::abs(double(gpu[i])-sum)>0.01+0.005*std::abs(sum))
      throw std::runtime_error("GPU patch projection differs from independent CPU calculation");
  }
  std::cout << "channels=" << hidden << " patch_width=" << width << " max_abs_error=" << max_error << '\n';
}
