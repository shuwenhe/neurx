#include "../../backend/platform/cuda/qwen35_vision_block.h"
#include "../../backend/platform/cuda/qwen35_vision_patch.h"
#include "../../src/runtime/model/qwen35_vision_binding.h"
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <iostream>
#include <stdexcept>
#include <string>
#include <vector>
using neurx::runtime::model::TensorSlice;
using neurx::runtime::model::Qwen35VisionBinding;
std::vector<float> read(const TensorSlice& s){std::vector<uint16_t> a(s.size()/2);s.copy(0,a.data(),s.size());std::vector<float> o(a.size());for(size_t i=0;i<a.size();++i){uint32_t b=uint32_t(a[i])<<16;std::memcpy(&o[i],&b,4);}return o;}
float bf(float x){uint32_t b;std::memcpy(&b,&x,4);b+=0x7fff+((b>>16)&1);b&=0xffff0000u;std::memcpy(&x,&b,4);return x;}
std::vector<float> linear(const std::vector<float>& x,const std::vector<float>& w,const std::vector<float>& b,int rows,int in,int out){std::vector<float> y(size_t(rows)*out);for(int r=0;r<rows;++r)for(int o=0;o<out;++o){double sum=b[o];for(int i=0;i<in;++i)sum+=double(x[size_t(r)*in+i])*w[size_t(o)*in+i];y[size_t(r)*out+o]=bf(float(sum));}return y;}
std::vector<float> norm(const std::vector<float>& x,const std::vector<float>& w,const std::vector<float>& b,int rows,int h){std::vector<float> y(x.size());for(int r=0;r<rows;++r){double mean=0;for(int i=0;i<h;++i)mean+=x[size_t(r)*h+i];mean/=h;double var=0;for(int i=0;i<h;++i){double d=x[size_t(r)*h+i]-mean;var+=d*d;}double inv=1/std::sqrt(var/h+1e-6);for(int i=0;i<h;++i)y[size_t(r)*h+i]=bf(float((x[size_t(r)*h+i]-mean)*inv*w[i]+b[i]));}return y;}
std::vector<float> cpu_block(const Qwen35VisionBinding& model,size_t layer,const std::vector<float>& input){
 const int n=4,h=int(model.config().hidden_size),heads=int(model.config().num_heads),dim=h/heads,m=int(model.config().intermediate_size);
 auto p="blocks."+std::to_string(layer)+".";auto get=[&](std::string s){return read(model.tensor(p+s));};
 auto x=norm(input,get("norm1.weight"),get("norm1.bias"),n,h);
 auto qkv=linear(x,get("attn.qkv.weight"),get("attn.qkv.bias"),n,h,3*h);
 for(int row=0;row<n;++row)for(int q=0;q<2;++q)for(int head=0;head<heads;++head)for(int f=0;f<dim/2;++f){int c=f<dim/4?row/2:row%2,frequency=f%(dim/4);double angle=c*std::pow(10000.0,-4.0*frequency/dim),cs=std::cos(angle),sn=std::sin(angle);size_t base=size_t(row)*3*h+q*h+head*dim;float a=qkv[base+f],b=qkv[base+dim/2+f];qkv[base+f]=bf(float(a*cs-b*sn));qkv[base+dim/2+f]=bf(float(b*cs+a*sn));}
 std::vector<float> att(size_t(n)*h);
 for(int row=0;row<n;++row)for(int head=0;head<heads;++head){double score[4],max=-1e300,den=0;for(int k=0;k<n;++k){double dot=0;for(int d=0;d<dim;++d)dot+=double(qkv[size_t(row)*3*h+head*dim+d])*qkv[size_t(k)*3*h+h+head*dim+d];score[k]=bf(bf(float(dot))*float(1/std::sqrt(double(dim))));max=std::max(max,score[k]);}for(double v:score)den+=std::exp(v-max);for(int d=0;d<dim;++d){double s=0;for(int k=0;k<n;++k)s+=bf(float(std::exp(score[k]-max)/den))*double(qkv[size_t(k)*3*h+2*h+head*dim+d]);att[size_t(row)*h+head*dim+d]=bf(float(s));}}
 auto a=linear(att,get("attn.proj.weight"),get("attn.proj.bias"),n,h,h);for(size_t i=0;i<a.size();++i)a[i]=bf(a[i]+input[i]);
 x=norm(a,get("norm2.weight"),get("norm2.bias"),n,h);
 auto ff=linear(x,get("mlp.linear_fc1.weight"),get("mlp.linear_fc1.bias"),n,h,m);
 for(float& v:ff){double z=v;v=bf(float(0.5*z*(1+std::tanh(std::sqrt(2.0/3.14159265358979323846)*(z+0.044715*z*z*z)))));}
 auto out=linear(ff,get("mlp.linear_fc2.weight"),get("mlp.linear_fc2.bias"),n,m,h);for(size_t i=0;i<out.size();++i)out[i]=bf(out[i]+a[i]);return out;
}
int main(int argc,char** argv){if(argc!=2)return 2;auto model=Qwen35VisionBinding::open(argv[1]);int h=int(model.config().hidden_size);auto w=read(model.tensor("patch_embed.proj.weight")),b=read(model.tensor("patch_embed.proj.bias"));int width=int(w.size()/h);std::vector<float> pix(4*size_t(width));for(int row=0;row<4;++row)for(int i=0;i<width;++i)pix[size_t(row)*width+i]=row==3?0.25f:(i%3==row?0.75f:-0.5f);auto state=neurx::cuda::hybrid::qwen35_vision_patch_embed(pix,w,b,width,h);double total=0;
 for(size_t layer=0;layer<model.config().depth;++layer){auto expected=cpu_block(model,layer,state);auto actual=neurx::cuda::hybrid::qwen35_vision_block(model,layer,state,2,2);double err=0,sq=0;for(size_t i=0;i<state.size();++i){double d=std::abs(double(actual[i])-expected[i]);err=std::max(err,d);sq+=d*d;if(d>0.15+0.05*std::abs(expected[i]))throw std::runtime_error("visual block mismatch layer "+std::to_string(layer));}total=std::max(total,err);std::cout<<"layer="<<layer<<" max_abs="<<err<<" rms="<<std::sqrt(sq/state.size())<<std::endl;state=std::move(actual);}
 std::cout<<"layers="<<model.config().depth<<" max_abs_error="<<total<<" reference=fp64_same_input\n";
}
