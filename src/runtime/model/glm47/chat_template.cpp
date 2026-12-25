#include "chat_template.h"
#include <cctype>
#include <stdexcept>
namespace neurx::glm47 {
namespace {
std::string strip(std::string x){size_t a=0,b=x.size();while(a<b && std::isspace(static_cast<unsigned char>(x[a])))a++;while(b>a && std::isspace(static_cast<unsigned char>(x[b-1])))b--;return x.substr(a,b-a);}
std::string trim_newlines(std::string x){size_t a=0,b=x.size();while(a<b && x[a]=='\n')a++;while(b>a && x[b-1]=='\n')b--;return x.substr(a,b-a);}
}
std::string render_chat(const std::vector<ChatMessage>& messages,bool add_generation,bool thinking){
 size_t last=messages.size();for(size_t i=0;i<messages.size();i++)if(messages[i].role=="user")last=i;std::string out="[gMASK]<sop>";
 for(size_t i=0;i<messages.size();i++) {const auto&m=messages[i];if(m.role=="user")out+="<|user|>"+m.content;else if(m.role=="system")out+="<|system|>"+m.content;else if(m.role=="assistant"){
  std::string reasoning,content=m.content;auto end=content.find("</think>");if(end!=std::string::npos){reasoning=trim_newlines(content.substr(0,end));auto begin=reasoning.rfind("<think>");if(begin!=std::string::npos)reasoning=reasoning.substr(begin+7);reasoning=trim_newlines(reasoning);content=content.substr(end+8);while(!content.empty() && content[0]=='\n')content.erase(0,1);}
  out+="<|assistant|>";if((last==messages.size() || i>last) && !reasoning.empty())out+="<think>"+strip(reasoning)+"</think>";else out+="</think>";out+=strip(content);
 }else if(m.role=="tool"){if(i==0 || messages[i-1].role!="tool")out+="<|observation|>";out+="<tool_response>"+m.content+"</tool_response>";}else throw std::invalid_argument("unsupported chat role");}
 if(add_generation)out+=thinking?"<|assistant|><think>":"<|assistant|></think>";
 return out;
}
}
