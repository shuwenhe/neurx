package main
func main() int {
    values := function_ssa_value[]()
    operands := int[]()
    types := string[]()
    i := 1
    for i <= 7 {
        values.push(function_ssa_value { id: i, op: "const_int", operands: int[]{}, block_id: 1, type_name: "int", symbol: "", field_names: string[](), integer_value: i, parameter_index: 0 })
        operands.push(i); types.push("int"); i = i + 1
    }
    value := function_ssa_value { id: 8, op: "call", operands: operands, block_id: 1, type_name: "int", symbol: "", field_names: string[](), integer_value: 0, parameter_index: 0 }
    values.push(value)
    f := function_ssa_function { symbol: "main", parameter_types: string[]{}, result_types: string[]{"int"}, blocks: function_ssa_block[]{}, entry_block: 1, exit_block: 1, external_library: "", external_symbol: "", calling_convention: "" }
    e := function_ssa_function { symbol: "foreign", parameter_types: types, result_types: string[]{"int"}, blocks: function_ssa_block[]{}, entry_block: -1, exit_block: -1, external_library: "libc", external_symbol: "bridge_sum7", calling_convention: "c" }
    fs := function_ssa_function[](); fs.push(f); fs.push(e)
    edge := function_ssa_call { caller: "main", callee: "foreign", block_id: 1, value_id: 8, external: true, external_library: "libc", external_symbol: "bridge_sum7", calling_convention: "c" }
    cs := function_ssa_call[](); cs.push(edge)
    p := function_ssa_program { globals: function_ssa_global[]{}, records: function_ssa_record[]{}, package_name: "main", entry_symbol: "main", functions: fs, calls: cs }
    if amd64_external_error(e) != "" { return 1 }
    println(amd64_emit_call_with_values(p, f, value, values))
    return 0
}
