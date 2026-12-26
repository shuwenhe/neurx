#pragma once
#include "generation.h"
#include <string>
namespace neurx::glm47 {
// Experimental synchronous, greedy, single-sequence GPU generation.
// No concurrent destruction, cancellation, sampling or production serving.
GenerationResult generate_gpu(const std::string& checkpoint,const std::vector<ChatMessage>& messages,const GenerationOptions& options,const GenerationProgress& progress={});
}
