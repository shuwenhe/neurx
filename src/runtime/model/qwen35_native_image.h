#pragma once
#include <string>
#include <vector>
#include <functional>
namespace neurx::runtime::model {
struct NativeImageConfig { int min_pixels, max_pixels, patch_size, temporal_patch_size, merge_size; float mean[3], stddev[3]; };
struct NativeImagePatches { int width, height, grid_h, grid_w, patch_width; std::vector<float> pixels; };
NativeImageConfig read_image_config(const std::string& model_directory);
using NativeImageObserver = std::function<void(int,int,int,int,const std::vector<float>&)>;
NativeImagePatches preprocess_image_file(const std::string& path, const NativeImageConfig& config,
                                        const NativeImageObserver& observer = {});
}
