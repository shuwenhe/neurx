#include "../../src/serving/native/glm47_stream_utf8.h"
#include <cassert>
#include <stdexcept>
#include <string>
int main() {
  neurx::serving::Utf8Chunks chunks;
  assert(chunks.append("A\xe4").compare("A") == 0);
  assert(chunks.append("\xbd").empty());
  assert(chunks.append("\xa0" "B") == "\xe4\xbd\xa0" "B");
  chunks.finish();
  bool failed = false;
  try { chunks.append("\xff"); } catch (const std::invalid_argument&) { failed = true; }
  assert(failed);
  neurx::serving::Utf8Chunks incomplete;
  incomplete.append("\xe4");
  failed = false;
  try { incomplete.finish(); } catch (const std::invalid_argument&) { failed = true; }
  assert(failed);
}
