package main
struct cell { int value }
func set(target* cell, string text) { target.value = len(text) }
func process(string[] items) int {
    state := cell { value: 0 }
    set(state*, items[0])
    return state.value
}
func main() int { return process(string[]{"abc"}) }
