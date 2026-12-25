#pragma once
#include <cstdint>
#include <map>
#include <string>
#include <vector>

namespace neurx::glm47 {
struct Tensor { std::string name; std::vector<uint64_t> dims; uint32_t type; uint64_t offset, bytes; };
struct Metadata { uint32_t type; uint64_t value_offset, value_bytes; };
class GgufReader {
 public:
  explicit GgufReader(const std::string& path);
  ~GgufReader();
  GgufReader(const GgufReader&) = delete;
  GgufReader& operator=(const GgufReader&) = delete;
  const std::map<std::string, Metadata>& metadata() const { return metadata_; }
  const std::vector<Tensor>& tensors() const { return tensors_; }
  const uint8_t* data(const Tensor& tensor) const;
  std::string string_value(const std::string& key) const;
  uint64_t uint_value(const std::string& key) const;
  int64_t int_value(const std::string& key) const;
  double float_value(const std::string& key) const;
  bool bool_value(const std::string& key) const;
  uint64_t array_size(const std::string& key) const;
  std::vector<std::string> array_strings(const std::string& key) const;
  std::vector<int64_t> array_ints(const std::string& key) const;
  int64_t array_int(const std::string& key, uint64_t index) const;
  uint64_t array_uint(const std::string& key, uint64_t index) const;
  std::string array_string(const std::string& key, uint64_t index) const;
 private:
  const Metadata& meta(const std::string& key) const;
  int fd_ = -1; const uint8_t* map_ = nullptr; uint64_t size_ = 0, data_start_ = 0;
  std::map<std::string, Metadata> metadata_; std::vector<Tensor> tensors_;
};
}
