#include "../../backend/platform/cuda/hybrid_moe_bf16.h"
#include "../../src/runtime/model/architecture_registry.h"
#include <nlohmann/json.hpp>
#include <cuda_runtime.h>
#include <iostream>
#include <cstring>
#include <unordered_map>
#include <memory>

using nlohmann::json;
using namespace neurx::cuda::hybrid;

namespace {
std::vector<float> bf16_bytes(const neurx::runtime::model::TensorSlice& slice){
  if(slice.dtype()!="BF16" || slice.size()%2)throw std::runtime_error("expected BF16 tensor");
  std::vector<uint8_t> raw(slice.size());slice.copy(0,raw.data(),raw.size());
  std::vector<float> out(raw.size()/2);
  for(size_t i=0;i<out.size();++i){
    uint32_t bits=(uint32_t(raw[2*i]) | (uint32_t(raw[2*i+1])<<8))<<16;
    std::memcpy(&out[i],&bits,4);
  }
  return out;
}
std::vector<float> bf16_tensor(const neurx::runtime::model::MappedWeightStore& store,const std::string& name){
  return bf16_bytes(store.tensor(name));
}
struct ModelExperts {
  std::shared_ptr<neurx::runtime::model::MappedWeightStore> store;
  std::string gate_up_name,down_name;
  std::unordered_map<int32_t,ExpertWeights> cache;
  ExpertWeights load(int32_t expert){
    auto it=cache.find(expert);
    if(it!=cache.end())return it->second;
    ExpertWeights e{bf16_bytes(store->expert(gate_up_name,expert)),
                    bf16_bytes(store->expert(down_name,expert))};
    cache.emplace(expert,e);
    return e;
  }
};
}

int main(int argc,char** argv){
  try{
    json j;std::cin>>j;
    MoEConfig c;
    MoEWeights w;
    int selected_layer=0;
    std::unique_ptr<ModelExperts> model_experts;
    if((argc==3 || argc==5) && std::string(argv[1])=="--model"){
      namespace m=neurx::runtime::model;
      auto adapter=m::ArchitectureRegistry::resolve(argv[2]);
      auto store=std::make_shared<m::MappedWeightStore>(m::MappedWeightStore::open(argv[2]));
      adapter.validate(*store);
      const auto& cfg=adapter.config();
      size_t layer=0;
      if(argc==5){
        if(std::string(argv[3])!="--layer")throw std::runtime_error("invalid layer option");
        layer=std::stoull(argv[4]);
        if(layer>=cfg.layer_types.size())throw std::runtime_error("layer out of range");
      }
      selected_layer=int(layer);
      c.hidden=int(cfg.hidden_size);c.experts=int(cfg.moe.experts);c.top_k=int(cfg.moe.top_k);
      c.intermediate=int(cfg.moe.intermediate);c.shared_intermediate=int(cfg.moe.shared_intermediate);
      if(j.at("hidden").get<int>()!=c.hidden)throw std::runtime_error("hidden mismatch");
      if(j.at("experts").get<int>()!=c.experts)throw std::runtime_error("experts mismatch");
      if(j.at("top_k").get<int>()!=c.top_k)throw std::runtime_error("top_k mismatch");
      std::string p="model.language_model.layers."+std::to_string(layer)+".mlp.";
      w.router=bf16_tensor(*store,p+"gate.weight");
      w.shared_gate=bf16_tensor(*store,p+"shared_expert_gate.weight");
      w.shared_gate_proj=bf16_tensor(*store,p+"shared_expert.gate_proj.weight");
      w.shared_up_proj=bf16_tensor(*store,p+"shared_expert.up_proj.weight");
      w.shared_down_proj=bf16_tensor(*store,p+"shared_expert.down_proj.weight");
      model_experts=std::make_unique<ModelExperts>(ModelExperts{store,p+"experts.gate_up_proj",p+"experts.down_proj"});
    }else{
      c.hidden=j.at("hidden");c.experts=j.at("experts");c.top_k=j.at("top_k");
      c.intermediate=j.at("intermediate");c.shared_intermediate=j.at("shared_intermediate");
      w.router=j.at("router").get<std::vector<float>>();
      w.shared_gate=j.at("shared_gate").get<std::vector<float>>();
      w.shared_gate_proj=j.at("shared_gate_proj").get<std::vector<float>>();
      w.shared_up_proj=j.at("shared_up_proj").get<std::vector<float>>();
      w.shared_down_proj=j.at("shared_down_proj").get<std::vector<float>>();
    }
    MoESession session(c,w,j.value("budget",uint64_t(64)<<20),j.value("headroom",uint64_t(256)<<20));
    auto input=j.at("x").get<std::vector<float>>();
    std::function<ExpertWeights(int32_t)> loader;
    if(model_experts) loader=[&](int32_t e){return model_experts->load(e);};
    else{
      if(j.contains("experts_gate_up_map") && j.contains("experts_down_map")){
        auto experts_gate_up=std::make_shared<std::unordered_map<int32_t,std::vector<float>>>();
        auto experts_down=std::make_shared<std::unordered_map<int32_t,std::vector<float>>>();
        for(const auto& item:j.at("experts_gate_up_map").items())(*experts_gate_up)[std::stoi(item.key())]=item.value().get<std::vector<float>>();
        for(const auto& item:j.at("experts_down_map").items())(*experts_down)[std::stoi(item.key())]=item.value().get<std::vector<float>>();
        loader=[experts_gate_up,experts_down](int32_t e){
          auto gu=experts_gate_up->find(e),dn=experts_down->find(e);
          if(gu==experts_gate_up->end() || dn==experts_down->end())throw std::runtime_error("missing sparse expert weights");
          return ExpertWeights{gu->second,dn->second};
        };
      }else{
        auto experts_gate_up=std::make_shared<std::vector<std::vector<float>>>(j.at("experts_gate_up").get<std::vector<std::vector<float>>>());
        auto experts_down=std::make_shared<std::vector<std::vector<float>>>(j.at("experts_down").get<std::vector<std::vector<float>>>());
        loader=[experts_gate_up,experts_down](int32_t e){
          if(e<0 || e>=int32_t(experts_gate_up->size()) || e>=int32_t(experts_down->size()))throw std::runtime_error("expert id out of range");
          return ExpertWeights{(*experts_gate_up)[e],(*experts_down)[e]};
        };
      }
    }
    size_t free_before=0,free_after=0,total=0;
    cudaMemGetInfo(&free_before,&total);
    auto out=session.forward(input,loader);
    cudaMemGetInfo(&free_after,&total);
    json result{
      {"layer",selected_layer},
      {"storage","BF16"},
      {"accumulation","FP32"},
      {"router_logits",out.router_logits},
      {"top_indices",out.top_indices},
      {"top_weights",out.top_weights},
      {"first_expert_gate",out.first_expert_gate},
      {"first_expert_up",out.first_expert_up},
      {"first_expert_silu",out.first_expert_silu},
      {"first_expert_down",out.first_expert_down},
      {"first_shared_gate",out.first_shared_gate},
      {"first_shared_pre_gate",out.first_shared_pre_gate},
      {"first_shared_up",out.first_shared_up},
      {"first_shared_down",out.first_shared_down},
      {"routed_output",out.routed_output},
      {"shared_output",out.shared_output},
      {"output",out.output},
      {"allocated",session.allocated_bytes()},
      {"free_before",free_before},
      {"free_after",free_after}
    };
    std::cout<<result.dump()<<'\n';
    return 0;
  }catch(const std::exception& e){
    std::cout<<json({{"error",e.what()}}).dump()<<'\n';
    return 1;
  }
}

