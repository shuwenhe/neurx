#include "../../src/runtime/model/qwen35_image_positions.h"
#include <cassert>
#include <cstdint>
#include <limits>
#include <stdexcept>
#include <vector>
using namespace neurx::runtime::model;
int main() {
  auto p = qwen35_image_positions(2, 2, 4, 6, 2);
  assert((p.time == std::vector<int>{0,1,2,2,2,2,2,2,5,6}));
  assert((p.height == std::vector<int>{0,1,2,2,2,3,3,3,5,6}));
  assert((p.width == std::vector<int>{0,1,2,3,4,2,3,4,5,6}));
  assert(p.next_position == 7);
  p = qwen35_image_positions(0, 0, 2, 2, 2);
  assert(p.time.size() == 1 && p.next_position == 1);
  for (auto args : {std::vector<int>{0,0,3,4,2}, std::vector<int>{0,0,2,2,0},
                    std::vector<int>{-1,0,2,2,2},
                    std::vector<int>{std::numeric_limits<int>::max(),0,2,2,2}}) {
    bool rejected=false;
    try { (void)qwen35_image_positions(args[0],args[1],args[2],args[3],args[4]); }
    catch (const std::exception&) { rejected=true; }
    assert(rejected);
  }
}
