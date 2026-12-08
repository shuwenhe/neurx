#pragma once
#include <vector>
namespace neurx::runtime::model {
struct Qwen35ImagePositions {
  std::vector<int> time, height, width;
  int next_position;
};
// Image grid dimensions are before spatial merge. Prefix/suffix include the
// vision delimiters and all other text tokens, but not image placeholders.
Qwen35ImagePositions qwen35_image_positions(int prefix_tokens, int suffix_tokens,
                                           int grid_height, int grid_width, int merge_size);
}
