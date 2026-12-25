#include "tokenizer.h"
#include <algorithm>
#include <limits>
#include <memory>
#include <stdexcept>
#include <unicode/regex.h>
#include <unicode/unistr.h>
#include <unicode/utf8.h>
namespace neurx::glm47 {
namespace {
std::string utf8(uint32_t c){std::string out;if(c<0x80)out.push_back(char(c));else if(c<0x800){out.push_back(char(0xc0|(c>>6)));out.push_back(char(0x80|(c&63)));}else{out.push_back(char(0xe0|(c>>12)));out.push_back(char(0x80|((c>>6)&63)));out.push_back(char(0x80|(c&63)));}return out;}
std::string key(const std::string&a,const std::string&b){return a+'\x1f'+b;}
}
GlmTokenizer::GlmTokenizer(const GgufReader& r){
 if(r.string_value("tokenizer.ggml.model")!="gpt2" || r.string_value("tokenizer.ggml.pre")!="glm4")throw std::runtime_error("unsupported tokenizer metadata");
 tokens_=r.array_strings("tokenizer.ggml.tokens");types_=r.array_ints("tokenizer.ggml.token_type");auto merges=r.array_strings("tokenizer.ggml.merges");if(tokens_.size()!=154880 || types_.size()!=tokens_.size() || merges.size()!=321649)throw std::runtime_error("unexpected tokenizer sizes");
 std::vector<int> bytes;for(int i=33;i<=126;i++)bytes.push_back(i);for(int i=161;i<=172;i++)bytes.push_back(i);for(int i=174;i<=255;i++)bytes.push_back(i);std::vector<int> points=bytes;int extra=0;for(int i=0;i<256;i++)if(std::find(bytes.begin(),bytes.end(),i)==bytes.end()){bytes.push_back(i);points.push_back(256+extra++);}byte_symbols_.resize(256);for(size_t i=0;i<bytes.size();i++){byte_symbols_[bytes[i]]=utf8(points[i]);byte_decode_[points[i]]=static_cast<uint8_t>(bytes[i]);}
 ids_.reserve(tokens_.size());for(size_t i=0;i<tokens_.size();i++){if(types_[i]!=1 && types_[i]!=3 && types_[i]!=4 && types_[i]!=5)throw std::runtime_error("unsupported token type");if(tokens_[i].empty() || !ids_.emplace(tokens_[i],static_cast<int32_t>(i)).second)throw std::runtime_error("invalid or duplicate token");if(types_[i]==3 || types_[i]==4)specials_.emplace_back(tokens_[i],static_cast<int32_t>(i));}
 ranks_.reserve(merges.size());size_t rank=0;for(const auto& m:merges){size_t split=m.find(' ');if(split==std::string::npos || split==0 || split+1>=m.size())throw std::runtime_error("invalid BPE merge");if(!ranks_.emplace(key(m.substr(0,split),m.substr(split+1)),rank++).second)throw std::runtime_error("duplicate BPE merge");}
}
int32_t GlmTokenizer::token_id(const std::string& t)const{auto i=ids_.find(t);return i==ids_.end()?-1:i->second;}
bool GlmTokenizer::is_control(int32_t i)const{return i>=0 && size_t(i)<types_.size() && types_[i]==3 && !(i>=154838 && i<=154840) && !(i>=154852 && i<=154855);}
bool GlmTokenizer::is_unused(int32_t i)const{return i<0 || size_t(i)>=types_.size() || types_[i]==5;}
std::vector<int32_t> GlmTokenizer::encode(const std::string& text,bool allow_special)const{
 static const char* pattern=R"((?i:'s|'t|'re|'ve|'m|'ll|'d)|[^\r\n\p{L}\p{N}]?\p{L}+|\p{N}{1,3}| ?[^\s\p{L}\p{N}]+[\r\n]*|\s*[\r\n]+|\s+(?!\S)|\s+)";
 UErrorCode status=U_ZERO_ERROR;std::unique_ptr<icu::RegexPattern> re(icu::RegexPattern::compile(icu::UnicodeString::fromUTF8(pattern),0,status));if(U_FAILURE(status)||!re)throw std::runtime_error("tokenizer regex compile failed");
 std::vector<int32_t> result;
 auto plain=[&](const std::string& s){icu::UnicodeString input=icu::UnicodeString::fromUTF8(s);status=U_ZERO_ERROR;std::unique_ptr<icu::RegexMatcher> match(re->matcher(input,status));if(U_FAILURE(status)||!match)throw std::runtime_error("tokenizer regex failed");int32_t cursor=0;
  auto piece=[&](const std::string& bytes){if(bytes.empty())return;std::vector<std::string> symbols;std::string encoded;for(unsigned char b:bytes){symbols.push_back(byte_symbols_[b]);encoded+=byte_symbols_[b];}auto whole=ids_.find(encoded);if(whole!=ids_.end() && types_[whole->second]==1){result.push_back(whole->second);return;}
   while(symbols.size()>1){size_t best=std::numeric_limits<size_t>::max(),at=0;for(size_t i=0;i+1<symbols.size();i++){auto it=ranks_.find(key(symbols[i],symbols[i+1]));if(it!=ranks_.end() && it->second<best){best=it->second;at=i;}}if(best==std::numeric_limits<size_t>::max())break;symbols[at]+=symbols[at+1];symbols.erase(symbols.begin()+at+1);}
   for(const auto& token:symbols){auto i=ids_.find(token);if(i==ids_.end() || types_[i->second]!=1)throw std::runtime_error("unencodable byte sequence");result.push_back(i->second);}};
  while(match->find(status)){int32_t start=match->start(status),end=match->end(status);if(U_FAILURE(status))throw std::runtime_error("tokenizer regex error");if(start>cursor){std::string gap;input.tempSubStringBetween(cursor,start).toUTF8String(gap);piece(gap);}std::string part;input.tempSubStringBetween(start,end).toUTF8String(part);piece(part);cursor=end;}
  if(U_FAILURE(status))throw std::runtime_error("tokenizer regex error");
  if(cursor<input.length()){std::string tail;input.tempSubString(cursor).toUTF8String(tail);piece(tail);}};
 if(!allow_special){plain(text);return result;}size_t cursor=0;while(cursor<text.size()){size_t best=std::string::npos,length=0;int32_t id=-1;for(const auto& [token,value]:specials_){size_t pos=text.find(token,cursor);if(pos<best || (pos==best && token.size()>length)){best=pos;length=token.size();id=value;}}if(best==std::string::npos){plain(text.substr(cursor));break;}if(best>cursor)plain(text.substr(cursor,best-cursor));result.push_back(id);cursor=best+length;}return result;
}
std::string GlmTokenizer::decode(const std::vector<int32_t>& ids,bool skip_special)const{std::string out;for(int32_t id:ids){if(is_unused(id))throw std::runtime_error("unused or invalid token id");const auto& t=tokens_[id];if(types_[id]==3 || types_[id]==4){if(!skip_special || !is_control(id))out+=t;continue;}int32_t at=0,n=static_cast<int32_t>(t.size());while(at<n){UChar32 c;U8_NEXT(t.data(),at,n,c);if(c<0)throw std::runtime_error("invalid vocabulary utf8");auto i=byte_decode_.find(static_cast<uint32_t>(c));if(i==byte_decode_.end())throw std::runtime_error("invalid byte-level vocabulary token");out.push_back(char(i->second));}}return out;}
}
