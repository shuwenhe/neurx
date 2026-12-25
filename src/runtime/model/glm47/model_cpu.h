#pragma once
#include "gguf_reader.h"
#include "layer_mla.h"
#include <cstdint>
#include <memory>
#include <string>
#include <vector>
namespace neurx::glm47 {
struct ManifestEntry {std::string name,role;std::vector<uint64_t> dims;uint32_t type;};
struct ModelTrace {std::vector<std::vector<float>> layer_outputs;std::vector<double> layer_ms;std::vector<float> final_hidden;double logits_ms=0;};
class GlmCpuSession;
// Fixed GLM-4.7-Flash checkpoint architecture. The mapped file must remain immutable.
// Model must outlive all sessions; neither model nor sessions are thread-safe for mutation.
class GlmCpuModel {
 public:
 explicit GlmCpuModel(const std::string& file);
 ~GlmCpuModel();
 GlmCpuModel(const GlmCpuModel&)=delete;GlmCpuModel& operator=(const GlmCpuModel&)=delete;
 size_t layer_count() const;size_t vocab_size() const;const std::vector<ManifestEntry>& manifest() const;
 std::unique_ptr<GlmCpuSession> create_session(size_t capacity,size_t kv_budget_bytes=512u*1024u*1024u) const;
 private: struct Impl;std::unique_ptr<Impl> impl_;friend class GlmCpuSession;
};
class GlmCpuSession {
 public:
 ~GlmCpuSession();
 GlmCpuSession(const GlmCpuSession&)=delete;GlmCpuSession& operator=(const GlmCpuSession&)=delete;
 std::vector<float> forward(uint32_t token,ModelTrace* trace=nullptr);
 size_t position() const;size_t kv_bytes() const;void reset();
 private: struct Impl;std::unique_ptr<Impl> impl_;explicit GlmCpuSession(const GlmCpuModel&,size_t);friend class GlmCpuModel;
};
}
