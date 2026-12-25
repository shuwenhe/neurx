#pragma once
#include <stdexcept>
#include <string>
#include <unicode/utf8.h>
namespace neurx::serving {
class Utf8Chunks {
 public:
  std::string append(const std::string& bytes) {
    pending_ += bytes;
    int32_t i = 0, end = static_cast<int32_t>(pending_.size());
    int32_t complete = 0;
    while (i < end) {
      int32_t start = i;
      UChar32 c;
      U8_NEXT(pending_.data(), i, end, c);
      if (c < 0) {
        unsigned char lead = static_cast<unsigned char>(pending_[start]);
        int need = lead >= 0xc2 && lead <= 0xdf ? 2 : lead >= 0xe0 && lead <= 0xef ? 3 : lead >= 0xf0 && lead <= 0xf4 ? 4 : 0;
        if (need && end - start < need) {
          for (int32_t j = start + 1; j < end; ++j)
            if ((static_cast<unsigned char>(pending_[j]) & 0xc0) != 0x80)
              throw std::invalid_argument("invalid UTF-8 stream");
          break;
        }
        throw std::invalid_argument("invalid UTF-8 stream");
      }
      complete = i;
    }
    auto result = pending_.substr(0, complete);
    pending_.erase(0, complete);
    return result;
  }
  void finish() const { if (!pending_.empty()) throw std::invalid_argument("incomplete UTF-8 stream"); }
 private:
  std::string pending_;
};
}
