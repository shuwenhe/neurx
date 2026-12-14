#include "qwen35_vision_encoder.h"
#include "qwen35_vision_block.h"
#include "qwen35_vision_merger.h"
#include "qwen35_vision_patch.h"
#include "qwen35_vision_position.h"
#include "qwen35_diagnostic_capture.h"
#include <cstdint>
#include <cstring>
#include <limits>
#include <stdexcept>
namespace neurx::cuda::hybrid {
namespace {
std::vector<float> read(const neurx::runtime::model::TensorSlice& s){if(s.dtype()!="BF16"||s.size()%2)throw std::runtime_error("invalid vision BF16 tensor");std::vector<uint16_t> a(s.size()/2);s.copy(0,a.data(),s.size());std::vector<float> out(a.size());for(size_t i=0;i<a.size();++i){uint32_t bits=uint32_t(a[i])<<16;std::memcpy(&out[i],&bits,4);}return out;}
}
Qwen35VisionEncoder::Qwen35VisionEncoder(const std::string& directory):model_(neurx::runtime::model::Qwen35VisionBinding::open(directory)){}
const neurx::runtime::model::Qwen35VisionConfig& Qwen35VisionEncoder::config()const{return model_.config();}
std::vector<float> Qwen35VisionEncoder::encode(const std::vector<float>& pixels,int gh,int gw,
    const std::function<void(size_t,const std::vector<float>&)>& trace)const {
 const auto& c=config();uint64_t width=c.in_channels*c.temporal_patch_size*c.patch_size*c.patch_size;
 if(width>INT32_MAX||c.hidden_size>INT32_MAX||gh<=0||gw<=0||int64_t(gh)*gw>1024||
    gh%int(c.spatial_merge_size)||gw%int(c.spatial_merge_size)||pixels.size()!=uint64_t(gh)*gw*width)
  throw std::invalid_argument("invalid vision image grid or patch payload");
 auto state=qwen35_vision_patch_embed(pixels,read(model_.tensor("patch_embed.proj.weight")),
     read(model_.tensor("patch_embed.proj.bias")),int(width),int(c.hidden_size));
 DiagnosticCapture capture;
 capture.write("patch_embedding",state,{size_t(gh*gw),size_t(c.hidden_size)});
 state=qwen35_vision_add_positions(model_,state,gh,gw);
 capture.write("vision_after_position",state,{size_t(gh*gw),size_t(c.hidden_size)});
 for(size_t i=0;i<c.depth;++i){state=qwen35_vision_block(model_,i,state,gh,gw);if(trace)trace(i,state);}
 return qwen35_vision_merger(model_,state);
}
}
