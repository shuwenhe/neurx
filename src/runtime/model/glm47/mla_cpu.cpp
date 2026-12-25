#include "mla_cpu.h"
#include "cpu_backend.h"
#include <algorithm>
#include <cmath>
#include <limits>
#include <stdexcept>
#include <utility>
namespace neurx::glm47 {
namespace {
size_t product(size_t a,size_t b){if(b && a>SIZE_MAX/b)throw std::invalid_argument("MLA size overflow");return a*b;}
size_t matrix_bytes(const MatrixView& m) {size_t block=0,n=0;switch(m.type){case 0:block=1;n=4;break;case 6:block=32;n=22;break;case 12:block=256;n=144;break;case 14:block=256;n=210;break;default:throw std::invalid_argument("MLA unsupported type");}if(!m.data || !m.rows || !m.columns || !m.experts || m.columns%block)throw std::invalid_argument("MLA invalid matrix");size_t slice=product(product(m.columns/block,n),m.rows);if(product(slice,m.experts)>m.bytes)throw std::invalid_argument("MLA truncated matrix");return slice;}
void check(const MatrixView& m,size_t rows,size_t cols,size_t count){if(m.rows!=rows || m.columns!=cols || m.experts!=count)throw std::invalid_argument("MLA matrix shape");matrix_bytes(m);}
void mv(const MatrixView& m,size_t head,const float* x,float* y){size_t n=matrix_bytes(m);if(head>=m.experts)throw std::invalid_argument("MLA head");quant_matvec(m.type,m.data+product(n,head),n,m.rows,m.columns,x,y);}
}
void rope_interleaved(float* v,size_t dim,size_t pos,double theta){if(!v || !dim || dim%2 || !std::isfinite(theta) || theta<=0)throw std::invalid_argument("invalid RoPE");for(size_t i=0;i<dim/2;i++){double angle=double(pos)*std::pow(theta,-double(2*i)/double(dim));double c=std::cos(angle),s=std::sin(angle);float a=v[2*i],b=v[2*i+1];v[2*i]=float(a*c-b*s);v[2*i+1]=float(a*s+b*c);}}
MlaCache::MlaCache(size_t layer,size_t cap,size_t latent,size_t rotary):layer_(layer),capacity_(cap),latent_dim_(latent),rotary_dim_(rotary){if(!cap || !latent || !rotary || rotary%2)throw std::invalid_argument("invalid cache shape");latent_.resize(product(cap,latent));rotary_.resize(product(cap,rotary));}
void MlaCache::rewind(size_t position){if(position>size_)throw std::invalid_argument("cache rewind beyond size");size_=position;}
void mla_step(const MlaConfig& c,const MlaWeights& w,size_t layer,const float* x,size_t position,MlaCache& cache,float* output,MlaTrace* trace){
 if(!x || !output || !c.hidden || !c.heads || !c.q_rank || !c.kv_rank || !c.nonrotary || !c.rotary || c.rotary%2 || !c.value_dim || !c.context || !w.q_norm || !w.kv_norm || w.q_norm_count!=c.q_rank || w.kv_norm_count!=c.kv_rank || layer!=cache.layer_ || cache.latent_dim_!=c.kv_rank || cache.rotary_dim_!=c.rotary || position!=cache.size_ || position>=cache.capacity_ || position>=c.context || !std::isfinite(c.attention_scale) || !std::isfinite(c.rope_base) || c.rope_base<=0)throw std::invalid_argument("invalid MLA request");
 size_t qdim=c.nonrotary+c.rotary;if(qdim<c.nonrotary || c.kv_rank>SIZE_MAX-c.rotary)throw std::invalid_argument("MLA dimension overflow");
 check(w.q_a,c.q_rank,c.hidden,1);check(w.q_b,product(c.heads,qdim),c.q_rank,1);check(w.kv_a,c.kv_rank+c.rotary,c.hidden,1);check(w.k_b,c.kv_rank,c.nonrotary,c.heads);check(w.v_b,c.value_dim,c.kv_rank,c.heads);check(w.out,c.hidden,product(c.heads,c.value_dim),1);
 std::vector<float> qa(c.q_rank),qnorm(c.q_rank),q(product(c.heads,qdim)),kv(c.kv_rank+c.rotary),latent(c.kv_rank),key(c.rotary),qabs(c.kv_rank),weighted(c.kv_rank),values(product(c.heads,c.value_dim)),result(c.hidden),scores(position+1),prob(position+1),all_scores,all_prob;
 if(trace){all_scores.reserve(product(c.heads,position+1));all_prob.reserve(product(c.heads,position+1));}
 mv(w.q_a,0,x,qa.data());rms_norm(qa.data(),w.q_norm,qnorm.data(),c.q_rank,c.norm_epsilon);mv(w.q_b,0,qnorm.data(),q.data());mv(w.kv_a,0,x,kv.data());rms_norm(kv.data(),w.kv_norm,latent.data(),c.kv_rank,c.norm_epsilon);std::copy(kv.begin()+c.kv_rank,kv.end(),key.begin());rope_interleaved(key.data(),c.rotary,position,c.rope_base);
 for(size_t h=0;h<c.heads;h++){
  float* query=q.data()+h*qdim;rope_interleaved(query+c.nonrotary,c.rotary,position,c.rope_base);mv(w.k_b,h,query,qabs.data());
  for(size_t t=0;t<=position;t++){const float* l=t==position?latent.data():cache.latent_.data()+t*c.kv_rank;const float* k=t==position?key.data():cache.rotary_.data()+t*c.rotary;float score=0;for(size_t j=0;j<c.kv_rank;j++)score+=qabs[j]*l[j];for(size_t j=0;j<c.rotary;j++)score+=query[c.nonrotary+j]*k[j];scores[t]=score*c.attention_scale;}
  softmax(scores.data(),prob.data(),prob.size());std::fill(weighted.begin(),weighted.end(),0.f);for(size_t t=0;t<=position;t++){const float* l=t==position?latent.data():cache.latent_.data()+t*c.kv_rank;for(size_t j=0;j<c.kv_rank;j++)weighted[j]+=prob[t]*l[j];}mv(w.v_b,h,weighted.data(),values.data()+h*c.value_dim);
  if(trace){all_scores.insert(all_scores.end(),scores.begin(),scores.end());all_prob.insert(all_prob.end(),prob.begin(),prob.end());}
 }
 mv(w.out,0,values.data(),result.data());
 if(trace){trace->query=q;trace->latent=latent;trace->rotary_key=key;trace->scores=std::move(all_scores);trace->probabilities=std::move(all_prob);trace->output=result;}
 std::copy(latent.begin(),latent.end(),cache.latent_.begin()+position*c.kv_rank);std::copy(key.begin(),key.end(),cache.rotary_.begin()+position*c.rotary);std::copy(result.begin(),result.end(),output);cache.size_++;
}
}
