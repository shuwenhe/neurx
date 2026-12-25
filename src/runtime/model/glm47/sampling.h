#pragma once
#include <cstddef>
#include <cstdint>
#include <random>
#include <vector>
namespace neurx::glm47 {
struct SamplingConfig {float temperature=0.f;size_t top_k=0;float top_p=1.f;float repetition_penalty=1.f;float frequency_penalty=0.f;};
void validate_sampling_config(const SamplingConfig& config);
class Sampler {public: explicit Sampler(uint64_t seed):rng_(seed){};int32_t select(const std::vector<float>& logits,const std::vector<int32_t>& history,const std::vector<uint8_t>& allowed,const SamplingConfig& config);private:std::mt19937_64 rng_;};
}
