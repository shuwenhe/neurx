#include "../../src/runtime/model/glm47/gguf_reader.h"
#include <iostream>
int main(int argc,char** argv) { try { if(argc!=2) return 2; neurx::glm47::GgufReader r(argv[1]); std::cout << "tensors=" << r.tensors().size() << " architecture=" << r.string_value("general.architecture") << '\n'; if(!r.tensors().empty()) (void)r.data(r.tensors()[0]); return 0; } catch(const std::exception& e) { std::cerr << e.what() << '\n'; return 1; } }
