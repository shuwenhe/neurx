package main
struct block { int[] successors }
func main() int {
    item := block { successors: [3, 4] }
    values := [item]
    if len(values[0].successors) != 2 { return 1 }
    return 0
}
