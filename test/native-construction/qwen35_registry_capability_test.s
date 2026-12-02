package main

// Capability probe only: single-threaded integer generations, no resource or FD.
registry_generation := 1
registry_live := 0

func registry_open() int {
    if registry_live != 0 { return 0 }
    if registry_generation >= 2147483647 { return 0 }
    registry_live = registry_generation
    return registry_live
}
func registry_close(int handle) bool {
    if handle == 0 || registry_live != handle { return false }
    registry_live = 0
    registry_generation = registry_generation + 1
    return true
}
func registry_valid(int handle) bool {
    return handle != 0 && registry_live == handle
}
func main() int {
    int first = registry_open()
    int copied = first
    if !registry_valid(first) || !registry_valid(copied) { return 1 }
    if !registry_close(first) || registry_valid(copied) { return 2 }
    if registry_close(copied) { return 3 }
    int second = registry_open()
    if second == first || !registry_valid(second) { return 4 }
    if registry_valid(copied) || registry_close(copied) { return 5 }
    if !registry_close(second) { return 6 }
    registry_generation = 2147483647
    if registry_open() != 0 { return 7 }
    return 0
}
