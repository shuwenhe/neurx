#include "qwen35_native_image.h"
#include <nlohmann/json.hpp>
#include <png.h>
#include <jpeglib.h>
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdint>
#include <fstream>
#include <limits>
#include <setjmp.h>
#include <stdexcept>
#include <vector>
namespace neurx::runtime::model {
namespace {
struct Image { int w,h; std::vector<float> rgb; };
struct JpegError { jpeg_error_mgr base; jmp_buf jump; };
void jpeg_fail(j_common_ptr c) { longjmp(reinterpret_cast<JpegError*>(c->err)->jump,1); }
Image load(const std::string& path) {
 std::ifstream f(path,std::ios::binary); unsigned char sig[8]{}; f.read(reinterpret_cast<char*>(sig),8); if(f.gcount()<2) throw std::runtime_error("image file is empty or inaccessible");
 if(!png_sig_cmp(sig,0,8)) {
  png_image p{}; p.version=PNG_IMAGE_VERSION; if(!png_image_begin_read_from_file(&p,path.c_str()))throw std::runtime_error("PNG header failed");
  if(p.width>100000 || p.height>100000 || uint64_t(p.width)*p.height>100000000) {png_image_free(&p);throw std::runtime_error("image too large");}
  p.format=PNG_FORMAT_RGBA; std::vector<unsigned char> rgba(PNG_IMAGE_SIZE(p)); if(!png_image_finish_read(&p,nullptr,rgba.data(),0,nullptr)){png_image_free(&p);throw std::runtime_error("PNG decode failed");}
  Image out{int(p.width),int(p.height),std::vector<float>(size_t(p.width)*p.height*3)}; for(size_t i=0;i<out.rgb.size()/3;++i)for(int c=0;c<3;++c)out.rgb[3*i+c]=float(rgba[4*i+c]); png_image_free(&p);return out;
 }
 if(sig[0]==0xff && sig[1]==0xd8){
  FILE* fp=std::fopen(path.c_str(),"rb"); if(!fp)throw std::runtime_error("JPEG open failed"); jpeg_decompress_struct j{}; JpegError err{}; j.err=jpeg_std_error(&err.base);err.base.error_exit=jpeg_fail;
  if(setjmp(err.jump)){jpeg_destroy_decompress(&j);std::fclose(fp);throw std::runtime_error("JPEG decode failed");}
  jpeg_create_decompress(&j);jpeg_stdio_src(&j,fp);jpeg_read_header(&j,TRUE);j.out_color_space=JCS_RGB;jpeg_start_decompress(&j);
  if(j.output_width>100000||j.output_height>100000||uint64_t(j.output_width)*j.output_height>100000000){jpeg_destroy_decompress(&j);std::fclose(fp);throw std::runtime_error("image too large");}
  Image out{int(j.output_width),int(j.output_height),std::vector<float>(size_t(j.output_width)*j.output_height*3)};
  std::vector<unsigned char> scanline(size_t(j.output_width)*3);
  while(j.output_scanline<j.output_height){JSAMPROW row=scanline.data();jpeg_read_scanlines(&j,&row,1);for(size_t x=0;x<size_t(j.output_width)*3;++x)out.rgb[size_t(j.output_scanline-1)*j.output_width*3+x]=float(scanline[x]);} jpeg_finish_decompress(&j);jpeg_destroy_decompress(&j);std::fclose(fp);return out;
 }
 throw std::runtime_error("only PNG and JPEG images are supported");
}
double cubic(double x){x=std::abs(x);if(x<1)return ((-0.5+2.0)*x-( -0.5+3.0))*x*x+1.0;if(x<2){return (((x-5)*x+8)*x-4)*-0.5;}return 0.0;}
// Pillow-compatible 8-bit bicubic coefficients use 22 fractional bits.
constexpr int kResizeFractionBits = 22;
struct ResampleAxis {std::vector<int> xmin,xmax;std::vector<std::vector<int32_t>> weights;};
ResampleAxis make_axis(int input_size,int output_size){
 ResampleAxis a;double scale=double(input_size)/output_size,filterscale=std::max(1.0,scale),support=2.0*filterscale;int ksize=int(std::ceil(support))*2+1;a.xmin.resize(output_size);a.xmax.resize(output_size);a.weights.resize(output_size,std::vector<int32_t>(ksize));
 for(int xx=0;xx<output_size;++xx){double center=(xx+0.5)*scale;int xmin=int(center-support+0.5);if(xmin<0)xmin=0;int xmax=int(center+support+0.5);if(xmax>input_size)xmax=input_size;int count=xmax-xmin;double sum=0;std::vector<double> weights(count);for(int x=0;x<count;++x){double w=cubic((x+xmin-center+0.5)*(1.0/filterscale));weights[x]=w;sum+=w;}for(int x=0;x<count;++x){double w=sum!=0?weights[x]/sum:weights[x];a.weights[xx][x]=static_cast<int32_t>(w*(1<<kResizeFractionBits)+(w<0?-0.5:0.5));}a.xmin[xx]=xmin;a.xmax[xx]=count;}
 return a;
}
unsigned char round_pixel(int64_t v){return static_cast<unsigned char>(std::clamp<int64_t>(v <= 0 ? 0 : v >> kResizeFractionBits, 0, 255));}
Image resize(const Image& in,int w,int h){
 if(w==in.w&&h==in.h)return in;
 auto xaxis=make_axis(in.w,w),yaxis=make_axis(in.h,h);std::vector<unsigned char> tmp(size_t(w)*in.h*3);
 for(int y=0;y<in.h;++y)for(int xx=0;xx<w;++xx)for(int c=0;c<3;++c){int64_t v=1<<(kResizeFractionBits-1);for(int x=0;x<xaxis.xmax[xx];++x)v+=int64_t(std::clamp(in.rgb[(size_t(y)*in.w+xaxis.xmin[xx]+x)*3+c],0.f,255.f))*xaxis.weights[xx][x];tmp[(size_t(y)*w+xx)*3+c]=round_pixel(v);}
 Image out{w,h,std::vector<float>(size_t(w)*h*3)};
 for(int yy=0;yy<h;++yy)for(int x=0;x<w;++x)for(int c=0;c<3;++c){int64_t v=1<<(kResizeFractionBits-1);for(int y=0;y<yaxis.xmax[yy];++y)v+=int64_t(tmp[(size_t(yaxis.xmin[yy]+y)*w+x)*3+c])*yaxis.weights[yy][y];out.rgb[(size_t(yy)*w+x)*3+c]=float(round_pixel(v));}
 return out;
}
}
NativeImageConfig read_image_config(const std::string& dir){std::ifstream f(dir+"/preprocessor_config.json");if(!f)throw std::runtime_error("missing preprocessor_config.json");auto j=nlohmann::json::parse(f);NativeImageConfig c{};c.min_pixels=j.at("size").at("shortest_edge").get<int>();c.max_pixels=j.at("size").at("longest_edge").get<int>();c.patch_size=j.at("patch_size").get<int>();c.temporal_patch_size=j.at("temporal_patch_size").get<int>();c.merge_size=j.at("merge_size").get<int>();for(int i=0;i<3;++i){c.mean[i]=j.at("image_mean").at(i).get<float>();c.stddev[i]=j.at("image_std").at(i).get<float>();if(c.stddev[i]<=0)throw std::invalid_argument("invalid image std");}if(c.min_pixels<=0||c.max_pixels<c.min_pixels||c.patch_size<=0||c.temporal_patch_size<=0||c.merge_size<=0||c.patch_size>128||c.merge_size>16||c.temporal_patch_size>16)throw std::invalid_argument("invalid image config");return c;}
NativeImagePatches preprocess_image_file(const std::string& path,const NativeImageConfig& c,const NativeImageObserver& observer){
 auto in=load(path);int factor=c.patch_size*c.merge_size;if(in.w<=0||in.h<=0||double(std::max(in.w,in.h))/std::min(in.w,in.h)>200)throw std::invalid_argument("invalid image dimensions or aspect ratio");
 int h=int(std::nearbyint(double(in.h)/factor))*factor,w=int(std::nearbyint(double(in.w)/factor))*factor;double area=double(in.w)*in.h;
 if(double(h)*w>c.max_pixels){double s=std::sqrt(area/c.max_pixels);h=std::max(factor,int(std::floor(in.h/s/factor))*factor);w=std::max(factor,int(std::floor(in.w/s/factor))*factor);}else if(double(h)*w<c.min_pixels){double s=std::sqrt(double(c.min_pixels)/area);h=int(std::ceil(in.h*s/factor))*factor;w=int(std::ceil(in.w*s/factor))*factor;}
 if(h<=0||w<=0||int64_t(h/c.patch_size)*(w/c.patch_size)>1024)throw std::invalid_argument("image exceeds 1024-patch encoder limit; choose explicit max_pixels");
 auto image=resize(in,w,h);if(observer)observer(in.w,in.h,w,h,image.rgb);int gh=h/c.patch_size,gw=w/c.patch_size,pw=3*c.temporal_patch_size*c.patch_size*c.patch_size;NativeImagePatches out{w,h,gh,gw,pw,std::vector<float>(size_t(gh)*gw*pw)};size_t i=0;
 for(int by=0;by<gh/c.merge_size;++by)for(int bx=0;bx<gw/c.merge_size;++bx)for(int dy=0;dy<c.merge_size;++dy)for(int dx=0;dx<c.merge_size;++dx)for(int ch=0;ch<3;++ch)for(int t=0;t<c.temporal_patch_size;++t)for(int py=0;py<c.patch_size;++py)for(int px=0;px<c.patch_size;++px){int y=(by*c.merge_size+dy)*c.patch_size+py,x=(bx*c.merge_size+dx)*c.patch_size+px; out.pixels[i++]=(image.rgb[(size_t(y)*w+x)*3+ch]/255.f-c.mean[ch])/c.stddev[ch];}
 return out;
}
}
