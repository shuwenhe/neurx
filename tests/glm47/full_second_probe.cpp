#include "../../src/runtime/model/glm47/model_cpu.h"
#include <iomanip>
#include <iostream>
int main(int argc,char**argv){try{if(argc!=2)return 2;neurx::glm47::GlmCpuModel model(argv[1]);auto session=model.create_session(2);session->forward(0);neurx::glm47::ModelTrace trace;auto logits=session->forward(1,&trace);std::cout<<std::setprecision(9);for(size_t l=0;l<trace.layer_outputs.size();l++)for(size_t i=0;i<trace.layer_outputs[l].size();i++)std::cout<<"layer "<<l<<' '<<i<<' '<<trace.layer_outputs[l][i]<<'\n';for(size_t i=0;i<trace.final_hidden.size();i++)std::cout<<"hidden "<<i<<' '<<trace.final_hidden[i]<<'\n';for(size_t i=0;i<logits.size();i++)std::cout<<"logit "<<i<<' '<<logits[i]<<'\n';}catch(const std::exception&e){std::cerr<<e.what()<<'\n';return 1;}}
