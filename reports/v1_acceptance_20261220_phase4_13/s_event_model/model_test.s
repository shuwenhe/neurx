package main
func main() int {
    // Exercise every state transition; compare with the specified transition table.
    state := 1
    for state <= 8 {
        target := 1
        for target <= 8 {
            e := Event { id: 1, sequence: 1, request: 7, owner: 9, state: state, invalid: 0 }
            actual := transition(e, target)
            valid := false
            if state == 1 && (target == 2 || target == 7 || target == 8) { valid = true }
            if state == 2 && (target == 3 || target == 7 || target == 8) { valid = true }
            if state == 3 && (target == 4 || target == 8) { valid = true }
            if state == 4 && (target == 5 || target == 8) { valid = true }
            if state == 5 && (target == 6 || target == 8) { valid = true }
            if valid {
                if actual.state != target || actual.invalid != 0 { return 1 }
            } else {
                if actual.state != state || actual.invalid != 1 { return 2 }
            }
            target = target + 1
        }
        state = state + 1
    }
    entries := Event[]()
    first := new_event(101, 1, 7, 9)
    entries.push(first)
    if classify_identity(entries, first) != 1 { return 3 }
    changed := new_event(101, 1, 7, 10)
    if classify_identity(entries, changed) != 2 { return 4 }
    second := new_event(102, 2, 7, 10)
    if classify_identity(entries, second) != 0 { return 5 }
    invalid_id := new_event(0, 2, 7, 10)
    if classify_identity(entries, invalid_id) != 3 { return 6 }
    return 0
}
