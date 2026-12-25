#include "../../src/runtime/model/glm47/gguf_reader.h"
#include <iostream>
int main(int argc,char**argv){try{if(argc!=2)return 2;neurx::glm47::GgufReader reader(argv[1]);std::cout<<reader.string_value("tokenizer.chat_template");}catch(const std::exception&e){std::cerr<<e.what()<<'\n';return 1;}}
