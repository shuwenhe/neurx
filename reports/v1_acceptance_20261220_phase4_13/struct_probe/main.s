package main
struct Event { int id; int seq; int owner }
func main() int {
    e := Event { id: 1099511627776, seq: 3, owner: 9 }
    if e.id != 1099511627776 { return 1 }
    if e.seq != 3 { return 2 }
    if e.owner != 9 { return 3 }
    return 0
}
