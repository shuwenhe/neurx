#pragma once
#include "gguf_reader.h"
#include <cstdint>
#include <string>
#include <unordered_map>
#include <vector>
namespace neurx::glm47 {
class GlmTokenizer {
 public:
 explicit GlmTokenizer(const GgufReader& reader);
 std::vector<int32_t> encode(const std::string& text,bool allow_special=true) const;
 std::string decode(const std::vector<int32_t>& ids,bool skip_special=false) const;
 size_t vocab_size() const{return tokens_.size();}
 int32_t token_id(const std::string& text)const;
 bool is_control(int32_t id) const; bool is_unused(int32_t id) const;
 private:
 std::vector<std::string> tokens_,byte_symbols_;std::vector<int64_t> types_;std::unordered_map<std::string,int32_t> ids_;std::unordered_map<std::string,size_t> ranks_;std::unordered_map<uint32_t,uint8_t> byte_decode_;std::vector<std::pair<std::string,int32_t>> specials_;
};
}
