#include "sampling.h"
#include <algorithm>
#include <cmath>
#include <limits>
#include <stdexcept>
namespace neurx::glm47 {
void validate_sampling_config(const SamplingConfig& c){if(!std::isfinite(c.temperature) || c.temperature<0 || !std::isfinite(c.top_p) || c.top_p<=0 || c.top_p>1 || !std::isfinite(c.repetition_penalty) || c.repetition_penalty<=0 || !std::isfinite(c.frequency_penalty))throw std::invalid_argument("invalid sampling configuration");}
int32_t Sampler::select(const std::vector<float>& logits,const std::vector<int32_t>& history,const std::vector<uint8_t>& allowed,const SamplingConfig& c){
 validate_sampling_config(c);
 if(logits.empty() || logits.size()!=allowed.size() || logits.size()>size_t(INT32_MAX))throw std::invalid_argument("invalid sampling input");
 std::vector<size_t> counts(logits.size(),0),ids;for(int32_t id:history){if(id<0 || size_t(id)>=logits.size())throw std::invalid_argument("history token out of range");counts[id]++;}std::vector<double> score(logits.size());for(size_t i=0;i<logits.size();i++){if(!std::isfinite(logits[i]))throw std::invalid_argument("nonfinite logit");if(!allowed[i])continue;double v=logits[i];if(counts[i]){v=v<0?v*c.repetition_penalty:v/c.repetition_penalty;v-=c.frequency_penalty*double(counts[i]);}score[i]=v;ids.push_back(i);}if(ids.empty())throw std::invalid_argument("no allowed tokens");
 std::sort(ids.begin(),ids.end(),[&](size_t a,size_t b){return score[a]==score[b]?a<b:score[a]>score[b];});if(c.temperature==0)return static_cast<int32_t>(ids[0]);if(c.top_k && ids.size()>c.top_k)ids.resize(c.top_k);
 std::vector<double> probs;probs.reserve(ids.size());double sum=0;for(size_t i:ids){double p=std::exp((score[i]-score[ids[0]])/c.temperature);probs.push_back(p);sum+=p;}double cutoff=c.top_p*sum,cumulative=0;size_t kept=0;for(double p:probs){cumulative+=p;kept++;if(cumulative>=cutoff)break;}ids.resize(kept);probs.resize(kept);double draw=std::generate_canonical<double,53>(rng_)*cumulative,acc=0;for(size_t i=0;i<ids.size();i++){acc+=probs[i];if(draw<acc)return static_cast<int32_t>(ids[i]);}return static_cast<int32_t>(ids.back());
}
}
