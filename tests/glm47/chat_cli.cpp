#include "../../src/runtime/model/glm47/chat_template.h"
#include <iostream>
int main(int argc,char**argv){try{if(argc<3)return 2;bool think=std::string(argv[1])=="1";std::vector<neurx::glm47::ChatMessage> m;for(int i=2;i<argc;i++){std::string s=argv[i];auto p=s.find(':');if(p==std::string::npos)return 2;m.push_back({s.substr(0,p),s.substr(p+1)});}std::cout<<neurx::glm47::render_chat(m,true,think);}catch(const std::exception&e){std::cerr<<e.what()<<'\n';return 1;}}
