#include "/app/shuwen/neurx/src/runtime/model/qwen35_native_image.cpp"
#include <fstream>
int main(){auto im=neurx::runtime::model::load("/app/shuwen/neurx/artifact/acceptance/qwen35_vision/text_card.jpg");std::ofstream f("/tmp/neurx_phase52_assets/decoded_native.f32",std::ios::binary);f.write(reinterpret_cast<const char*>(im.rgb.data()),im.rgb.size()*sizeof(float));return f?0:1;}
