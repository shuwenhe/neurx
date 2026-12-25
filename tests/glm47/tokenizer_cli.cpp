#include "../../src/runtime/model/glm47/tokenizer.h"
#include <iostream>
#include <sstream>
int main(int argc,char**argv){try{if(argc!=4)return 2;neurx::glm47::GgufReader r(argv[1]);neurx::glm47::GlmTokenizer t(r);std::string mode=argv[2];if(mode=="encode"){auto ids=t.encode(argv[3]);for(size_t i=0;i<ids.size();i++)std::cout<<(i?",":"")<<ids[i];}else if(mode=="decode" || mode=="decode_skip"){std::stringstream ss(argv[3]);std::string v;std::vector<int32_t> ids;while(std::getline(ss,v,','))if(!v.empty())ids.push_back(std::stoi(v));std::cout<<t.decode(ids,mode=="decode_skip");}else return 2;}catch(const std::exception&e){std::cerr<<e.what()<<'\n';return 1;}}
