#include "qwen35_native_reference.h"
#include <algorithm>
#include <cmath>
#include <cstring>
#include <limits>
#include <numeric>
#include <stdexcept>
namespace neurx::reference {
float bf16_to_float(uint16_t value) { uint32_t bits=uint32_t(value)<<16;float out;std::memcpy(&out,&bits,4);return out; }
uint16_t float_to_bf16(float value) {
 uint32_t bits;std::memcpy(&bits,&value,4);
 if((bits&0x7f800000u)==0x7f800000u && (bits&0x007fffffu)) return uint16_t((bits>>16)|0x0040u);
 return uint16_t((bits+0x7fffu+((bits>>16)&1u))>>16);
}
std::vector<double> matvec(const std::vector<double>& a,const std::vector<double>& x,size_t rows,size_t cols) {
 if(!rows || !cols || rows>std::numeric_limits<size_t>::max()/cols || a.size()!=rows*cols || x.size()!=cols)throw std::invalid_argument("matvec shape mismatch");
 std::vector<double> result(rows);
 for(size_t i=0;i<rows;++i)for(size_t j=0;j<cols;++j)result[i]+=a[i*cols+j]*x[j];
 return result;
}
std::vector<double> softmax(const std::vector<double>& logits) {
 if(logits.empty() || std::any_of(logits.begin(),logits.end(),[](double v){return !std::isfinite(v);}))throw std::invalid_argument("invalid logits");
 double max=*std::max_element(logits.begin(),logits.end()),sum=0;std::vector<double> out;
 for(double x:logits){out.push_back(std::exp(x-max));sum+=out.back();}
 for(auto& x:out)x/=sum;
 return out;
}
std::vector<size_t> top_k(const std::vector<double>& values,size_t k) {
 if(!k || k>values.size() || std::any_of(values.begin(),values.end(),[](double x){return !std::isfinite(x);}))throw std::invalid_argument("invalid topk");
 std::vector<size_t> ids(values.size());std::iota(ids.begin(),ids.end(),0);
 std::stable_sort(ids.begin(),ids.end(),[&](size_t a,size_t b){return values[a]>values[b];});ids.resize(k);return ids;
}
std::vector<double> residual(const std::vector<double>& a,const std::vector<double>& b) {
 if(a.size()!=b.size())throw std::invalid_argument("residual shape mismatch");auto out=a;for(size_t i=0;i<a.size();++i)out[i]+=b[i];return out;
}
namespace {
std::vector<double> feed_forward(const std::vector<double>& x,const std::vector<double>& gate,const std::vector<double>& up,const std::vector<double>& down,size_t inter) {
 auto g=matvec(gate,x,inter,x.size()),u=matvec(up,x,inter,x.size());
 for(size_t i=0;i<inter;++i)g[i]=g[i]/(1+std::exp(-g[i]))*u[i];
 return matvec(down,g,x.size(),inter);
}
}
MoeTrace moe(const MoeInput& in,const std::function<Expert(size_t)>& loader) {
 if(!in.hidden || !in.intermediate || !in.shared_intermediate || in.input.size()!=in.hidden || in.shared_gate.size()!=in.hidden)throw std::invalid_argument("invalid MoE config");
 MoeTrace t;t.logits=matvec(in.router,in.input,in.experts,in.hidden);t.probabilities=softmax(t.logits);t.indices=top_k(t.probabilities,in.top_k);
 double sum=0;for(auto id:t.indices)sum+=t.probabilities[id];
 t.routed.assign(in.hidden,0);
 for(auto id:t.indices) {
  double w=t.probabilities[id]/sum;t.weights.push_back(w);auto e=loader(id);
  if(in.intermediate>std::numeric_limits<size_t>::max()/in.hidden)throw std::invalid_argument("expert shape overflow");
  size_t n=in.intermediate*in.hidden;
  if(n>std::numeric_limits<size_t>::max()/2 || e.gate_up.size()!=2*n)throw std::invalid_argument("expert gate shape mismatch");
  std::vector<double> gate(e.gate_up.begin(),e.gate_up.begin()+n),up(e.gate_up.begin()+n,e.gate_up.end());
  auto y=feed_forward(in.input,gate,up,e.down,in.intermediate);
  for(size_t i=0;i<in.hidden;++i)t.routed[i]+=w*y[i];
 }
 t.shared=feed_forward(in.input,in.shared_gate_proj,in.shared_up_proj,in.shared_down_proj,in.shared_intermediate);
 double gate=matvec(in.shared_gate,in.input,1,in.hidden)[0],scale=1/(1+std::exp(-gate));
 for(auto& value:t.shared)value*=scale;
 t.output=residual(t.routed,t.shared);return t;
}
}
