#include "qwen35_model_session.h"
#include "qwen35_vision_encoder.h"
#include "qwen35_conversation.h"
#include "qwen35_diagnostic_capture.h"
#include "qwen35_status.h"
#include <cuda_runtime_api.h>
#include <unistd.h>
#include "../../../src/runtime/model/bpe_tokenizer.h"
#include "../../../src/runtime/model/qwen35_native_image.h"
#include <nlohmann/json.hpp>
#include <algorithm>
#include <charconv>
#include <chrono>
#include <cstdint>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <optional>
#include <stdexcept>
#include <string>
#include <vector>
using namespace neurx::cuda::hybrid;
using neurx::runtime::model::bpe_tokenizer;
using Clock=std::chrono::steady_clock;
extern "C" long s_native_entry(long operation,long value);
double elapsed(Clock::time_point t){return std::chrono::duration<double>(Clock::now()-t).count();}
int positive(const char* s){int x=0;const std::string v(s);auto r=std::from_chars(v.data(),v.data()+v.size(),x);if(r.ec!=std::errc{}||r.ptr!=v.data()+v.size()||x<=0)throw std::invalid_argument("invalid generation limit");return x;}
int main(int argc,char** argv){try{
 const bool native=argc>1 && std::string(argv[1])=="--native-image";
 if((native&&(argc<5||argc>6))||(!native&&(argc<4||argc>11)))throw std::invalid_argument("usage: qwen35_vision_chat --native-image MODEL_DIR IMAGE MAX_NEW_TOKENS [MAX_PIXELS] | MODEL_DIR PATCH_FILE MAX_NEW_TOKENS [PATCH_FILE ...]");
 const std::string dir=argv[native?2:1];int max_tokens=positive(argv[native?4:3]);auto start=Clock::now();
 DiagnosticCapture capture;
 Qwen35Status status;status.session_id=static_cast<uint64_t>(getpid());
 struct EncodedImage{int gh,gw;std::vector<float> visual;std::optional<int> width,height;};std::vector<EncodedImage> images;
 {Qwen35VisionEncoder encoder(dir);
  if(native){auto config=neurx::runtime::model::read_image_config(dir);if(argc==6){config.max_pixels=positive(argv[5]);if(config.max_pixels<config.min_pixels)throw std::invalid_argument("max pixels below checkpoint minimum");}int original_w=0,original_h=0;neurx::runtime::model::NativeImageObserver observer=[&](int ow,int oh,int w,int h,const std::vector<float>& rgb){original_w=ow;original_h=oh;if(capture.enabled()){capture.write("original_size_wh",std::vector<int32_t>{ow,oh},{2});capture.write("resize_rgb",rgb,{size_t(h),size_t(w),3});}};auto image=neurx::runtime::model::preprocess_image_file(argv[3],config,observer);if(image.patch_width!=1536)throw std::invalid_argument("unsupported checkpoint patch dimensions");std::cerr<<"native_resize="<<image.width<<"x"<<image.height<<" grid="<<image.grid_h<<"x"<<image.grid_w<<" max_pixels="<<config.max_pixels<<'\n';capture.write("pixel_values",image.pixels,{size_t(image.grid_h*image.grid_w),size_t(image.patch_width)});capture.write("image_grid_thw",std::vector<int32_t>{1,image.grid_h,image.grid_w},{3});auto trace=[&](size_t layer,const std::vector<float>& state){capture.write("vision_layer_"+std::to_string(layer),state,{size_t(image.grid_h*image.grid_w),state.size()/size_t(image.grid_h*image.grid_w)});};++status.vision_encoder_calls;auto visual=encoder.encode(image.pixels,image.grid_h,image.grid_w,capture.enabled()?trace:std::function<void(size_t,const std::vector<float>&)>{});capture.write("vision_merger",visual,{visual.size()/2048,2048});images.push_back({image.grid_h,image.grid_w,std::move(visual),original_w,original_h});}
  else for(int arg=2;arg<argc;++arg){if(arg==3)continue;
   std::ifstream f(argv[arg],std::ios::binary);char magic[8];uint32_t gh=0,gw=0,width=0;
   f.read(magic,8);f.read(reinterpret_cast<char*>(&gh),4);f.read(reinterpret_cast<char*>(&gw),4);f.read(reinterpret_cast<char*>(&width),4);
   if(!f||std::string(magic,8)!="NQ35VIS1"||gh==0||gw==0||gh>1024||gw>1024||uint64_t(gh)*gw>1024||width!=1536||
      std::filesystem::file_size(argv[arg])!=20+uint64_t(gh)*gw*width*sizeof(float))throw std::invalid_argument("invalid image patch file");
   std::vector<float> pixels(size_t(gh)*gw*width);f.read(reinterpret_cast<char*>(pixels.data()),pixels.size()*sizeof(float));if(!f)throw std::runtime_error("truncated image patch file");
   ++status.vision_encoder_calls;images.push_back({int(gh),int(gw),encoder.encode(pixels,int(gh),int(gw)),std::nullopt,std::nullopt});
  }
 }
 const double vision_s=elapsed(start);
 auto tokenizer=bpe_tokenizer::from_directory(dir);std::ifstream gen(dir+"/generation_config.json");if(!gen)throw std::runtime_error("missing generation config");auto j=nlohmann::json::parse(gen);auto eos=j.at("eos_token_id").is_array()?j.at("eos_token_id").get<std::vector<int32_t>>():std::vector<int32_t>{j.at("eos_token_id").get<int32_t>()};
 int32_t image_id=tokenizer.token_id("<|image_pad|>");if(image_id<0)throw std::runtime_error("invalid image token");
 for(const auto& image:images)if(image.visual.size()%2048)throw std::runtime_error("invalid visual embeddings");
 Qwen35Conversation conversation([&](const std::string& s,bool special){return tokenizer.encode(s,special);});
 Qwen35ModelSession model(dir,2048,64,12ULL<<30,512ULL<<20);std::cerr<<"vision_s="<<vision_s<<" weight_binding_s="<<model.binding_seconds()<<" tracked_device_bytes="<<model.allocated_bytes()<<'\n';
 std::string prompt;bool first=true,ever_generated=false,capture_session_active=true;
 while(std::getline(std::cin,prompt)){if(prompt.empty())continue;
  if(prompt=="/exit")break;
  if(prompt=="/help"){std::cerr<<"Available commands: /image PATH, /reset, /status [--json], /help, /exit\n";continue;}
  if(prompt=="/status" || prompt=="/status --json"){
   status.context_tokens=model.length();status.vision_tokens=0;
   for(const auto& image:images)status.vision_tokens+=image.visual.size()/2048;
   status.image_width=images.size()==1?images[0].width:std::nullopt;status.image_height=images.size()==1?images[0].height:std::nullopt;
   size_t available=0,total=0;if(cudaMemGetInfo(&available,&total)==cudaSuccess){status.gpu_memory_free=available;status.gpu_memory_total=total;}else{status.gpu_memory_free.reset();status.gpu_memory_total.reset();}
   std::ifstream statm("/proc/self/statm");uint64_t size=0,resident=0;if(statm>>size>>resident)status.cpu_rss=resident*static_cast<uint64_t>(sysconf(_SC_PAGESIZE));else status.cpu_rss.reset();
   std::cout<<status.json().dump()<<std::endl;continue;
  }
  if(prompt=="/image" || prompt.rfind("/image ",0)==0){
   if(capture.enabled()){std::cerr<<"image_load_error: replacement unavailable while diagnostic capture is enabled\n";continue;}
   std::vector<EncodedImage> replacement;
   try{
    const std::string path=prompt.size()>7?prompt.substr(7):std::string{};
    if(path.empty())throw std::invalid_argument("image path is required");
    auto config=neurx::runtime::model::read_image_config(dir);
    if(native&&argc==6){config.max_pixels=positive(argv[5]);if(config.max_pixels<config.min_pixels)throw std::invalid_argument("max pixels below checkpoint minimum");}
    int original_w=0,original_h=0;auto image=neurx::runtime::model::preprocess_image_file(path,config,[&](int ow,int oh,int,int,const std::vector<float>&){original_w=ow;original_h=oh;});
    if(image.patch_width!=1536)throw std::invalid_argument("unsupported checkpoint patch dimensions");
    Qwen35VisionEncoder encoder(dir);
    ++status.vision_encoder_calls;auto visual=encoder.encode(image.pixels,image.grid_h,image.grid_w);
    if(visual.empty()||visual.size()%2048)throw std::runtime_error("invalid visual embeddings");
    replacement.push_back({image.grid_h,image.grid_w,std::move(visual),original_w,original_h});
   }catch(const std::exception& error){std::cerr<<"image_load_error: "<<error.what()<<'\n';continue;}
   model.reset();conversation.reset();images.swap(replacement);first=true;capture_session_active=false;status.session_generation=s_native_entry(1,status.session_generation);
   std::cerr<<"image_replaced\n";continue;
  }
  if(prompt=="/reset"){model.reset();conversation.reset();images.clear();first=true;capture_session_active=false;status.session_generation=s_native_entry(1,status.session_generation);std::cerr<<"session_reset\n";if(capture.enabled())std::cerr<<"capture_disabled_after_reset\n";continue;}if(prompt[0]=='/'){std::cerr<<"unsupported_command: "<<prompt.substr(0,prompt.find(' '))<<'\n';continue;}status.request_id=s_native_entry(2,status.request_id);std::vector<int32_t> tokens;std::vector<Qwen35ImageSpan> spans;
  if(first){tokens=tokenizer.encode("<|im_start|>user\n");
   for(const auto& image:images){auto marker=tokenizer.encode("<|vision_start|>");tokens.insert(tokens.end(),marker.begin(),marker.end());size_t offset=tokens.size();tokens.insert(tokens.end(),image.visual.size()/2048,image_id);spans.push_back({offset,image.visual,image.gh,image.gw});marker=tokenizer.encode("<|vision_end|>");tokens.insert(tokens.end(),marker.begin(),marker.end());}
   auto text=tokenizer.encode(prompt,false);tokens.insert(tokens.end(),text.begin(),text.end());auto tail=tokenizer.encode("<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n");tokens.insert(tokens.end(),tail.begin(),tail.end());}
  else tokens=conversation.begin_turn(prompt);
  if(tokens.size()+max_tokens>size_t(2048-model.length()+1))throw std::invalid_argument("prompt and response exceed context");
  bool initial_turn=first;if(initial_turn&&capture_session_active)capture.write("input_ids",tokens,{tokens.size()});auto begin=Clock::now();auto logits=(first&&!spans.empty())?model.prefill_images(tokens,spans):model.prefill(tokens);double prefill=elapsed(begin);if(initial_turn&&capture_session_active)capture.write("first_token_logits",logits,{logits.size()});first=false;
  auto greedy=[&](const std::vector<float>& values){int32_t best=-1;for(size_t i=0;i<values.size();++i)if(tokenizer.has_token_id(i)&&(best<0||values[i]>values[best]))best=int32_t(i);if(best<0)throw std::runtime_error("empty vocabulary");return best;};
  int32_t token=greedy(logits);double ttft=elapsed(begin),cpp_first_token=(initial_turn&&!ever_generated)?elapsed(start):ttft,decode_s=0;ever_generated=true;int generated=0,steps=0;const char* finish_reason="eos";std::optional<int32_t> pending;
  for(int i=0;i<max_tokens;++i){if(std::find(eos.begin(),eos.end(),token)!=eos.end())break;++generated;std::cout<<tokenizer.decode({token},true)<<std::flush;if(i+1==max_tokens){pending=token;finish_reason="truncated";break;}auto t=Clock::now();logits=model.decode(token);token=greedy(logits);decode_s+=elapsed(t);++steps;}
  status.generated_tokens=generated;status.last_ttft_ms=ttft*1000;status.last_decode_tps=decode_s>0?steps/decode_s:0;status.last_finish_reason=finish_reason;
  conversation.finish_turn(pending);std::cout<<std::endl;std::cerr<<"cpp_first_token_s="<<cpp_first_token<<" prompt_tokens="<<tokens.size()<<" generated_tokens="<<generated<<" prefill_s="<<prefill<<" ttft_s="<<ttft<<" decode_s="<<decode_s<<" decode_tokens_per_s="<<(decode_s>0?steps/decode_s:0)<<" session_tokens="<<model.length()<<" finish_reason="<<finish_reason<<'\n';
 }
 return 0;
 }catch(const std::exception& e){std::cerr<<"NeurX image inference: "<<e.what()<<'\n';return 1;}}
