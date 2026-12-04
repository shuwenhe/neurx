package native_codegen_test
func main() int {
    values := function_ssa_value[]()
    values.push(function_ssa_value { id: 1, op: "const_int", operands: int[]{}, block_id: 1, type_name: "int", integer_value: 7 })
    values.push(function_ssa_value { id: 2, op: "call", operands: int[]{1}, block_id: 1, type_name: "int" })
    block := function_ssa_block { id: 1, label: "entry", values: values, predecessors: int[]{}, successors: int[]{}, terminator: "return", terminator_values: int[]{2} }
    entry := function_ssa_function { symbol: "sample.main", parameter_types: string[]{}, result_types: string[]{"int"}, blocks: function_ssa_block[]{block}, entry_block: 1, exit_block: 1 }
    ext := function_ssa_function { symbol: "sample.foreign", parameter_types: string[]{"int"}, result_types: string[]{"int"}, blocks: function_ssa_block[]{}, entry_block: -1, exit_block: -1, external_library: "libc", external_symbol: "bridge_negative", calling_convention: "c" }
    edge := function_ssa_call { caller: "sample.main", callee: "sample.foreign", block_id: 1, value_id: 2, external: true, external_library: "libc", external_symbol: "bridge_negative", calling_convention: "c" }
    program := function_ssa_program { globals: function_ssa_global[]{}, records: function_ssa_record[]{}, package_name: "sample", entry_symbol: "sample.main", functions: function_ssa_function[]{entry, ext}, calls: function_ssa_call[]{edge} }
    emitted := emit_function_ssa_amd64(program)
    if emitted.error != "" { eprintln(emitted.error); return 1 }
    println(emitted.assembly)
    return 0
}
