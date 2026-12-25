#include "layer_mla.h"
#include "cpu_backend.h"
#include <algorithm>
#include <cmath>
#include <stdexcept>
#include <utility>
namespace neurx::glm47 {
void layer_mla_step(const MlaConfig& c,const LayerMlaWeights& w,size_t layer,const float* input,size_t pos,MlaCache& cache,size_t topk,float scaling,float epsilon,float* output,LayerMlaTrace* trace){
 if(!input || !output || !w.input_norm || !w.ffn_norm || w.input_norm_count!=c.hidden || w.ffn_norm_count!=c.hidden || pos!=cache.size()) throw std::invalid_argument("invalid layer arguments");
 std::vector<float> n(c.hidden),a(c.hidden),res(c.hidden),ffn(c.hidden),feed(c.hidden),result(c.hidden);MlaTrace attention;MoeTrace mt;
 rms_norm(input,w.input_norm,n.data(),c.hidden,epsilon);
 try{
  mla_step(c,w.attention,layer,n.data(),pos,cache,a.data(),trace?&attention:nullptr);
  for(size_t i=0;i<c.hidden;i++)res[i]=input[i]+a[i];
  rms_norm(res.data(),w.ffn_norm,ffn.data(),c.hidden,epsilon);
  if(w.use_moe)moe_forward(w.moe,ffn.data(),c.hidden,topk,scaling,feed.data(),trace?&mt:nullptr);
  else {
   auto& g=w.dense_gate;auto& u=w.dense_up;auto& d=w.dense_down;size_t mid=g.rows;
   if(!mid || g.columns!=c.hidden || g.experts!=1 || u.rows!=mid || u.columns!=c.hidden || u.experts!=1 || d.rows!=c.hidden || d.columns!=mid || d.experts!=1)throw std::invalid_argument("dense FFN shape");
   std::vector<float> gate(mid),up(mid);quant_matvec(g.type,g.data,g.bytes,mid,c.hidden,ffn.data(),gate.data());quant_matvec(u.type,u.data,u.bytes,mid,c.hidden,ffn.data(),up.data());
   for(size_t i=0;i<mid;i++){float v=gate[i];gate[i]=(v>=0?v/(1+std::exp(-v)):v*std::exp(v)/(1+std::exp(v)))*up[i];}quant_matvec(d.type,d.data,d.bytes,c.hidden,mid,gate.data(),feed.data());
  }
  for(size_t i=0;i<c.hidden;i++)result[i]=res[i]+feed[i];
  if(trace){trace->normalized_input=std::move(n);trace->attention_residual=std::move(res);trace->normalized_ffn=std::move(ffn);trace->feed_forward=std::move(feed);trace->output=result;trace->attention=std::move(attention);trace->moe=std::move(mt);}
  std::copy(result.begin(),result.end(),output);
 }catch(...){cache.rewind(pos);throw;}
}
}
