#include "moe_cpu.h"
#include "cpu_backend.h"
#include <algorithm>
#include <cmath>
#include <stdexcept>
#include <utility>
namespace neurx::glm47 {
namespace {
size_t mul(size_t a,size_t b) { if(b && a>SIZE_MAX/b) throw std::invalid_argument("matrix size overflow"); return a*b; }
size_t matrix_size(const MatrixView& m) {
 if(!m.data || !m.rows || !m.columns || !m.experts) throw std::invalid_argument("invalid matrix");
 size_t block=0,bytes=0; switch(m.type) {case 0:block=1;bytes=4;break;case 6:block=32;bytes=22;break;case 12:block=256;bytes=144;break;case 14:block=256;bytes=210;break;default:throw std::invalid_argument("unsupported matrix type");}
 if(m.columns%block) throw std::invalid_argument("invalid matrix block width");
 size_t size=mul(mul(m.columns/block,bytes),m.rows);
 if(mul(size,m.experts)>m.bytes) throw std::invalid_argument("truncated matrix");
 return size;
}
void apply(const MatrixView& m,size_t expert,const float* x,float* y) {size_t bytes=matrix_size(m); if(expert>=m.experts) throw std::invalid_argument("expert index"); quant_matvec(m.type,m.data+mul(expert,bytes),bytes,m.rows,m.columns,x,y);}
void check(const MatrixView& m,size_t rows,size_t cols,size_t experts) {matrix_size(m);if(m.rows!=rows || m.columns!=cols || m.experts!=experts) throw std::invalid_argument("matrix shape mismatch");}
void expert(const MatrixView& gate,const MatrixView& up,const MatrixView& down,size_t e,const float* x,std::vector<float>& a,std::vector<float>& b,std::vector<float>& z) {
 apply(gate,e,x,a.data()); apply(up,e,x,b.data());
 for(size_t i=0;i<a.size();i++) {float v=a[i];a[i]=(v>=0?v/(1+std::exp(-v)):v*std::exp(v)/(1+std::exp(v)))*b[i];}
 apply(down,e,a.data(),z.data());
}
}
void moe_forward(const MoeWeights& w,const float* x,size_t hidden,size_t k,float scaling,float* output,MoeTrace* trace) {
 if(!x || !output || !w.bias || !hidden || !w.router.rows || !k || k>w.router.rows || w.bias_count!=w.router.rows) throw std::invalid_argument("invalid MoE arguments");
 size_t count=w.router.rows, mid=w.expert_gate.rows, shared=w.shared_gate.rows;
 check(w.router,count,hidden,1); check(w.expert_gate,mid,hidden,count); check(w.expert_up,mid,hidden,count); check(w.expert_down,hidden,mid,count);
 check(w.shared_gate,shared,hidden,1); check(w.shared_up,shared,hidden,1); check(w.shared_down,hidden,shared,1);
 std::vector<float> logits(count),weights(k),result(hidden,0),a(std::max(mid,shared)),b(a.size()),z(hidden); std::vector<size_t> ids(k);
 apply(w.router,0,x,logits.data()); route_experts(logits.data(),w.bias,count,k,scaling,ids.data(),weights.data());
 a.resize(mid); b.resize(mid);
 for(size_t i=0;i<k;i++) {expert(w.expert_gate,w.expert_up,w.expert_down,ids[i],x,a,b,z);for(size_t j=0;j<hidden;j++) result[j]+=weights[i]*z[j];}
 a.resize(shared);b.resize(shared); expert(w.shared_gate,w.shared_up,w.shared_down,0,x,a,b,z); for(size_t j=0;j<hidden;j++) result[j]+=z[j];
 std::copy(result.begin(),result.end(),output); if(trace) {trace->logits=std::move(logits);trace->weights=std::move(weights);trace->selected=std::move(ids);}
}
}
