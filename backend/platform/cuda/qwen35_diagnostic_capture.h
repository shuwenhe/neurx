#pragma once
#include <cstdlib>
#include <cstdint>
#include <filesystem>
#include <fstream>
#include <stdexcept>
#include <string>
#include <type_traits>
#include <vector>
namespace neurx::cuda::hybrid {
class DiagnosticCapture {
 public:
  DiagnosticCapture() { const char* p=std::getenv("NEURX_QWEN35_CAPTURE_DIR"); if(p && *p) { dir_=p; if(!std::filesystem::is_directory(dir_)) throw std::runtime_error("capture directory must exist"); } }
  bool enabled() const { return !dir_.empty(); }
  template<class T> void write(const std::string& name,const std::vector<T>& data,const std::vector<size_t>& shape) const {
    if(!enabled()) return;
    size_t n=1; for(auto d:shape) { if(!d || n>SIZE_MAX/d) throw std::runtime_error("invalid capture shape"); n*=d; } if(n!=data.size()) throw std::runtime_error("capture shape mismatch");
    const auto raw=std::filesystem::path(dir_)/(name+(sizeof(T)==4 && std::is_floating_point<T>::value ? ".f32" : ".i32"));
    const auto meta=std::filesystem::path(dir_)/(name+".json");
    if(std::filesystem::exists(raw)||std::filesystem::exists(meta)) throw std::runtime_error("capture file already exists");
    std::ofstream f(raw,std::ios::binary); f.write(reinterpret_cast<const char*>(data.data()),data.size()*sizeof(T)); if(!f) throw std::runtime_error("capture write failed");
    std::ofstream j(meta); j<<"{\"shape\":["; for(size_t i=0;i<shape.size();++i){if(i)j<<',';j<<shape[i];} j<<"],\"dtype\":\""<<(std::is_floating_point<T>::value ? "float32" : "int32")<<"\"}"; if(!j) throw std::runtime_error("capture metadata write failed");
  }
 private: std::string dir_;
};
}
