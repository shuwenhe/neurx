#pragma once
// Optional synchronous inspection of live production buffers. Disabled by default.
#include <cuda_runtime.h>
#include <cstddef>
#include <functional>
#include <limits>
#include <stdexcept>
#include <vector>
namespace neurx::cuda::hybrid {
struct VisionObserver {
 std::function<bool(size_t,const char*,const char*,size_t)> select;
 std::function<void(size_t,const char*,const char*,const std::vector<float>&,size_t,size_t)> capture;
};
inline thread_local VisionObserver* vision_observer=nullptr;
inline thread_local size_t vision_observer_layer=0;
inline thread_local const char* vision_observer_operator="";
struct VisionObserverGuard { VisionObserver* old; explicit VisionObserverGuard(VisionObserver* p):old(vision_observer){vision_observer=p;} ~VisionObserverGuard(){vision_observer=old;} VisionObserverGuard(const VisionObserverGuard&)=delete; };
struct VisionObserverScope { size_t layer;const char* op;VisionObserverScope(size_t l,const char* o):layer(vision_observer_layer),op(vision_observer_operator){vision_observer_layer=l;vision_observer_operator=o;}~VisionObserverScope(){vision_observer_layer=layer;vision_observer_operator=op;} VisionObserverScope(const VisionObserverScope&)=delete;VisionObserverScope& operator=(const VisionObserverScope&)=delete; };
inline void observe_vision_device(const char* stage,const float* ptr,size_t rows,size_t cols){auto* o=vision_observer;if(!o||!o->select||!o->capture)return;if(!ptr||!rows||!cols||rows>std::numeric_limits<size_t>::max()/cols||rows*cols>std::numeric_limits<size_t>::max()/sizeof(float))throw std::invalid_argument("invalid observer device tensor shape");size_t count=rows*cols;if(!o->select(vision_observer_layer,vision_observer_operator,stage,count))return;std::vector<float> data(count);auto e=cudaMemcpy(data.data(),ptr,count*sizeof(float),cudaMemcpyDeviceToHost);if(e!=cudaSuccess)throw std::runtime_error(cudaGetErrorString(e));o->capture(vision_observer_layer,vision_observer_operator,stage,data,rows,cols);}
}
