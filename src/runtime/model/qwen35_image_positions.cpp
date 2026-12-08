#include "qwen35_image_positions.h"
#include <algorithm>
#include <cstdint>
#include <stdexcept>

namespace neurx::runtime::model {
Qwen35ImagePositions qwen35_image_positions(int prefix, int suffix, int height, int width, int merge) {
  if (prefix < 0 || suffix < 0 || height <= 0 || width <= 0 || merge <= 0 ||
      height % merge || width % merge)
    throw std::invalid_argument("invalid image position dimensions");
  const int h=height/merge, w=width/merge;
  const int64_t count=int64_t(prefix)+int64_t(h)*w+suffix;
  const int64_t next=int64_t(prefix)+std::max(h,w)+suffix;
  // Bound allocations independently of the decoder's actual context admission.
  if (count > 1048576 || next > 1048576)
    throw std::invalid_argument("image positions exceed supported size");
  Qwen35ImagePositions result{{},{},{},static_cast<int>(next)};
  result.time.reserve(count); result.height.reserve(count); result.width.reserve(count);
  auto text=[&](int pos) {result.time.push_back(pos); result.height.push_back(pos); result.width.push_back(pos);};
  for (int i=0;i<prefix;++i) text(i);
  for (int row=0;row<h;++row) for (int col=0;col<w;++col) {
    result.time.push_back(prefix); result.height.push_back(prefix+row); result.width.push_back(prefix+col);
  }
  const int end=prefix+std::max(h,w);
  for (int i=0;i<suffix;++i) text(end+i);
  return result;
}
}
