#pragma once
#include <string>
#include <vector>
namespace neurx::glm47 {
struct ChatMessage {std::string role,content;};
// Text-only subset of the checkpoint template, default clear_thinking behavior.
// Structured tool-call objects and template tools are deliberately unsupported.
std::string render_chat(const std::vector<ChatMessage>& messages,bool add_generation_prompt,bool enable_thinking);
}
