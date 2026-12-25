#include "layer_cpu.h"
#include "cpu_backend.h"
#include <algorithm>
#include <stdexcept>
#include <vector>
namespace neurx::glm47 {
namespace {
void mv(const MatrixView& m,size_t rows,size_t cols,const float* x,float* y) {
 if(m.rows!=rows || m.columns!=cols || m.experts!=1)throw std::invalid_argument("single-token matrix shape mismatch");
 quant_matvec(m.type,m.data,m.bytes,rows,cols,x,y);
}
}
void layer_single_token(const SingleTokenLayerWeights& w,const float* x,size_t hidden,size_t topk,float scaling,float eps,float latent_eps,float* output,SingleTokenTrace* trace) {
 if(!x || !output || !hidden || !w.attention_norm || w.attention_norm_size!=hidden || !w.ffn_norm || w.ffn_norm_size!=hidden || !w.kv_norm || !w.kv_norm_size || w.kv_a.rows<w.kv_norm_size || !w.value_b.rows) throw std::invalid_argument("invalid single-token layer");
 std::vector<float> norm(hidden),kv(w.kv_a.rows),latent(w.kv_norm_size),value(w.value_b.rows),attention(hidden),residual(hidden),ffn(hidden),moe(hidden),result(hidden);
 rms_norm(x,w.attention_norm,norm.data(),hidden,eps); mv(w.kv_a,w.kv_a.rows,hidden,norm.data(),kv.data()); rms_norm(kv.data(),w.kv_norm,latent.data(),latent.size(),latent_eps);
 mv(w.value_b,value.size(),latent.size(),latent.data(),value.data()); mv(w.attention_output,hidden,value.size(),value.data(),attention.data());
 for(size_t i=0;i<hidden;i++) residual[i]=x[i]+attention[i];
 rms_norm(residual.data(),w.ffn_norm,ffn.data(),hidden,eps);
 MoeTrace routing; moe_forward(w.moe,ffn.data(),hidden,topk,scaling,moe.data(),trace?&routing:nullptr);
 for(size_t i=0;i<hidden;i++)result[i]=residual[i]+moe[i];
 std::copy(result.begin(),result.end(),output);
 if(trace) {trace->normalized_input=std::move(norm); trace->kv=std::move(kv); trace->attention=std::move(attention); trace->attention_residual=std::move(residual); trace->normalized_ffn=std::move(ffn); trace->moe=std::move(moe); trace->output=std::move(result); trace->routing=std::move(routing);}
}
}
