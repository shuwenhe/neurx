package main
struct edge { int value; bool external }
func main() int {
    item := edge { value: 1 };
    edges := [item];
    picked := edges[0];
    if picked.external { return 1 }
    return 0
}
