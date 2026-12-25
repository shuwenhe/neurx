#include "gguf_reader.h"
#include <algorithm>
#include <cstring>
#include <limits>
#include <set>
#include <stdexcept>
#include <sys/mman.h>
#include <sys/stat.h>
#include <fcntl.h>
#include <unistd.h>

namespace neurx::glm47 {
namespace {
[[noreturn]] void fail(const std::string& s) { throw std::runtime_error("GGUF: " + s); }
uint64_t mul(uint64_t a, uint64_t b) { if (b && a > UINT64_MAX/b) fail("integer overflow"); return a*b; }
struct Cursor {
 const uint8_t* p; uint64_t size, pos=0;
 void take(uint64_t n) { if(n>size-pos) fail("truncated file"); pos+=n; }
 uint64_t number(unsigned n) { if(n>8 || n>size-pos) fail("truncated number"); uint64_t x=0; for(unsigned i=0;i<n;++i) x |= uint64_t(p[pos+i])<<(8*i); pos+=n; return x; }
 std::string str() { auto n=number(8); if(n>size-pos || n>std::numeric_limits<size_t>::max()) fail("invalid string length"); std::string s(reinterpret_cast<const char*>(p+pos),static_cast<size_t>(n)); take(n); return s; }
 void value(uint32_t t, bool array=false) {
  static const unsigned widths[]={1,1,2,2,4,4,4,1,0,0,8,8,8};
  if(t>12) fail("unsupported metadata type");
  if(widths[t]) { take(widths[t]); return; }
  if(t==8) { auto n=number(8); take(n); return; }
  if(array) fail("nested metadata array");
  auto subtype=number(4); auto count=number(8); if(subtype>12 || subtype==9) fail("unsupported array type");
  if(widths[subtype]) { take(mul(count,widths[subtype])); return; }
  if(count>(size-pos)/8) fail("invalid array count");
  for(uint64_t i=0;i<count;++i) value(static_cast<uint32_t>(subtype),true);
 }
};
}
GgufReader::GgufReader(const std::string& path) {
 try {
  fd_=open(path.c_str(),O_RDONLY|O_CLOEXEC); if(fd_<0) fail("cannot open file");
  struct stat st{}; if(fstat(fd_,&st) || !S_ISREG(st.st_mode) || st.st_size<0) fail("invalid file");
  size_=static_cast<uint64_t>(st.st_size); if(!size_ || size_>std::numeric_limits<size_t>::max()) fail("invalid file size");
  auto m=mmap(nullptr,static_cast<size_t>(size_),PROT_READ,MAP_PRIVATE,fd_,0); if(m==MAP_FAILED) fail("mmap failed"); map_=static_cast<const uint8_t*>(m);
  Cursor c{map_,size_}; if(c.number(4)!=0x46554747 || c.number(4)!=3) fail("expected GGUF v3 little-endian");
  auto nt=c.number(8), nm=c.number(8); if(nt>size_/24 || nm>size_/12) fail("invalid directory counts");
  uint64_t alignment=32;
  for(uint64_t i=0;i<nm;++i) {
   auto k=c.str(); auto t=static_cast<uint32_t>(c.number(4)); auto start=c.pos; c.value(t);
   if(!metadata_.emplace(k,Metadata{t,start,c.pos-start}).second) fail("duplicate metadata key");
   if(k.rfind("split.",0)==0) fail("split GGUF unsupported");
   if(k=="general.alignment") { if(t!=4) fail("invalid alignment type"); Cursor a{map_+start,c.pos-start}; alignment=a.number(4); }
  }
  if(!alignment || (alignment & (alignment-1)) || alignment>1048576) fail("invalid alignment");
  std::set<std::string> names;
  for(uint64_t i=0;i<nt;++i) {
   Tensor t{}; t.name=c.str(); if(t.name.empty() || !names.insert(t.name).second) fail("empty or duplicate tensor name");
   auto nd=c.number(4); if(nd<1 || nd>4) fail("invalid tensor dimensions");
   uint64_t elements=1; for(uint64_t j=0;j<nd;++j) { auto d=c.number(8); if(!d) fail("zero dimension"); t.dims.push_back(d); elements=mul(elements,d); }
   t.type=static_cast<uint32_t>(c.number(4)); t.offset=c.number(8);
   uint64_t block=0, bytes=0; switch(t.type) { case 0:block=1;bytes=4;break; case 6:block=32;bytes=22;break; case 12:block=256;bytes=144;break; case 14:block=256;bytes=210;break; default:fail("unsupported tensor type " + std::to_string(t.type)); }
   if(t.dims[0]%block) fail("invalid quantized row width");
   t.bytes=mul(elements/block,bytes);
   if(t.offset%alignment) fail("misaligned tensor offset");
   tensors_.push_back(std::move(t));
  }
  if(c.pos>UINT64_MAX-(alignment-1)) fail("alignment overflow");
  data_start_=(c.pos+alignment-1)&~(alignment-1);
  if(data_start_>size_) fail("truncated padding");
  std::vector<std::pair<uint64_t,uint64_t>> intervals;
  for(const auto& t:tensors_) { if(t.offset>size_-data_start_ || t.bytes>size_-data_start_-t.offset) fail("truncated tensor " + t.name); intervals.emplace_back(t.offset,t.offset+t.bytes); }
  std::sort(intervals.begin(),intervals.end()); for(size_t i=1;i<intervals.size();++i) if(intervals[i].first<intervals[i-1].second) fail("overlapping tensors");
 } catch(...) { if(map_) munmap(const_cast<uint8_t*>(map_),static_cast<size_t>(size_)); if(fd_>=0) close(fd_); throw; }
}
GgufReader::~GgufReader() { if(map_) munmap(const_cast<uint8_t*>(map_),static_cast<size_t>(size_)); if(fd_>=0) close(fd_); }
const uint8_t* GgufReader::data(const Tensor& t) const { for(const auto& x:tensors_) if(&x==&t) return map_+data_start_+t.offset; fail("tensor not owned by reader"); }
std::string GgufReader::string_value(const std::string& k) const { auto it=metadata_.find(k); if(it==metadata_.end() || it->second.type!=8) fail("missing string metadata " + k); Cursor c{map_+it->second.value_offset,it->second.value_bytes}; return c.str(); }
const Metadata& GgufReader::meta(const std::string& k) const { auto i=metadata_.find(k); if(i==metadata_.end()) fail("missing metadata " + k); return i->second; }
uint64_t GgufReader::uint_value(const std::string& k) const {
 const auto& m=meta(k); unsigned n=m.type==0?1:m.type==2?2:m.type==4?4:m.type==10?8:0; if(!n) fail("expected unsigned metadata " + k); Cursor c{map_+m.value_offset,m.value_bytes}; return c.number(n);
}
int64_t GgufReader::int_value(const std::string& k) const {
 const auto& m=meta(k); unsigned n=m.type==1?1:m.type==3?2:m.type==5?4:m.type==11?8:0; if(!n) fail("expected signed metadata " + k); Cursor c{map_+m.value_offset,m.value_bytes}; uint64_t u=c.number(n); if(n<8 && (u & (uint64_t(1)<<(n*8-1)))) u|=(UINT64_MAX<<(n*8)); int64_t result; std::memcpy(&result,&u,8); return result;
}
double GgufReader::float_value(const std::string& k) const {
 const auto& m=meta(k); Cursor c{map_+m.value_offset,m.value_bytes}; if(m.type==6) { uint32_t u=static_cast<uint32_t>(c.number(4)); float x; std::memcpy(&x,&u,4); return x; } if(m.type==12) { uint64_t u=c.number(8); double x; std::memcpy(&x,&u,8); return x; } fail("expected floating metadata " + k);
}
bool GgufReader::bool_value(const std::string& k) const { const auto& m=meta(k); if(m.type!=7) fail("expected boolean metadata " + k); Cursor c{map_+m.value_offset,m.value_bytes}; auto b=c.number(1); if(b>1) fail("invalid boolean"); return b!=0; }
uint64_t GgufReader::array_size(const std::string& k) const { const auto& m=meta(k); if(m.type!=9) fail("expected array metadata " + k); Cursor c{map_+m.value_offset,m.value_bytes}; c.number(4); return c.number(8); }
uint64_t GgufReader::array_uint(const std::string& k,uint64_t index) const {
 const auto& m=meta(k); if(m.type!=9) fail("expected array metadata " + k); Cursor c{map_+m.value_offset,m.value_bytes}; auto t=c.number(4), count=c.number(8); unsigned n=t==0?1:t==2?2:t==4?4:t==10?8:0; if(!n || index>=count) fail("invalid unsigned array access"); c.take(mul(index,n)); return c.number(n);
}
std::vector<std::string> GgufReader::array_strings(const std::string& k) const {
 const auto& m=meta(k); if(m.type!=9) fail("expected array metadata " + k); Cursor c{map_+m.value_offset,m.value_bytes}; auto t=c.number(4),count=c.number(8);if(t!=8 || count>(m.value_bytes-12)/8 || count>SIZE_MAX/sizeof(std::string))fail("invalid string array");std::vector<std::string> out;out.reserve(static_cast<size_t>(count));for(uint64_t i=0;i<count;i++)out.push_back(c.str());return out;
}
std::vector<int64_t> GgufReader::array_ints(const std::string& k) const {
 const auto& m=meta(k);if(m.type!=9)fail("expected array metadata " + k);Cursor c{map_+m.value_offset,m.value_bytes};auto t=c.number(4),count=c.number(8);unsigned n=t==1?1:t==3?2:t==5?4:t==11?8:0;if(!n || count>(m.value_bytes-12)/n || count>SIZE_MAX/sizeof(int64_t))fail("invalid signed array");std::vector<int64_t> out;out.reserve(static_cast<size_t>(count));for(uint64_t i=0;i<count;i++){uint64_t u=c.number(n);if(n<8 && (u & (uint64_t(1)<<(n*8-1))))u|=UINT64_MAX<<(n*8);int64_t v;std::memcpy(&v,&u,8);out.push_back(v);}return out;
}
int64_t GgufReader::array_int(const std::string& k,uint64_t index) const {
 const auto& m=meta(k); if(m.type!=9) fail("expected array metadata " + k); Cursor c{map_+m.value_offset,m.value_bytes}; auto t=c.number(4), count=c.number(8); unsigned n=t==1?1:t==3?2:t==5?4:t==11?8:0; if(!n || index>=count) fail("invalid signed array access"); c.take(mul(index,n)); uint64_t u=c.number(n); if(n<8 && (u & (uint64_t(1)<<(n*8-1)))) u|=UINT64_MAX<<(n*8); int64_t result; std::memcpy(&result,&u,8); return result;
}
std::string GgufReader::array_string(const std::string& k,uint64_t index) const {
 const auto& m=meta(k); if(m.type!=9) fail("expected array metadata " + k); Cursor c{map_+m.value_offset,m.value_bytes}; auto t=c.number(4), count=c.number(8); if(t!=8 || index>=count) fail("invalid string array access"); for(uint64_t i=0;i<index;i++) c.value(8,true); return c.str();
}

}
