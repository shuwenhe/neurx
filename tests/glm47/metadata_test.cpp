#include "../../src/runtime/model/glm47/gguf_reader.h"
#include <cmath>
#include <iostream>
int main(int argc,char** argv) { try { if(argc!=2)return 2; neurx::glm47::GgufReader r(argv[1]); if(r.uint_value("u")!=123 || r.int_value("i")!=-17 || std::abs(r.float_value("f")-1.5)>1e-6 || !r.bool_value("b") || r.array_size("a")!=2 || r.array_string("a",1)!="world" || r.array_uint("n",2)!=9 || r.array_int("signed",1)!=-2) return 1; try { (void)r.array_string("a",2);return 1; } catch(const std::exception&) {} try { (void)r.uint_value("i");return 1; } catch(const std::exception&) {} std::cout<<"PASS typed scalar and array metadata\n"; } catch(const std::exception& e) { std::cerr<<e.what()<<'\n';return 1; } }
