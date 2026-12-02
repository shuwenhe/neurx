#pragma once
#include <cstddef>
#include <cstdint>
#include <functional>
#include <vector>
namespace neurx::reference {
float bf16_to_float(uint16_t bits);
uint16_t float_to_bf16(float value);
std::vector<double> matvec(const std::vector<double>& matrix,const std::vector<double>& input,size_t rows,size_t columns);
std::vector<double> softmax(const std::vector<double>& logits);
std::vector<size_t> top_k(const std::vector<double>& values,size_t k);
std::vector<double> residual(const std::vector<double>& a,const std::vector<double>& b);
struct Expert { std::vector<double> gate_up,down; };
struct MoeInput {
 size_t hidden=0,experts=0,top_k=0,intermediate=0,shared_intermediate=0;
 std::vector<double> input,router,shared_gate,shared_gate_proj,shared_up_proj,shared_down_proj;
};
struct MoeTrace {
 std::vector<double> logits,probabilities,weights,routed,shared,output;
 std::vector<size_t> indices;
};
MoeTrace moe(const MoeInput& input,const std::function<Expert(size_t)>& load_expert);
}
