package main
// Diagnostic-only event state model. IDs are caller supplied and not persisted.
// 1 generated, 2 admission pending, 3 accepted, 4 sent,
// 5 acknowledged, 6 checkpointed, 7 rejected, 8 unresolved.
struct Event { int id; int sequence; int request; int owner; int state; int invalid }
func new_event(int id, int sequence, int request, int owner) Event {
    return Event { id: id, sequence: sequence, request: request, owner: owner, state: 1, invalid: 0 }
}
func transition(Event input, int next) Event {
    e := input
    valid := false
    if e.state == 1 && (next == 2 || next == 7 || next == 8) { valid = true }
    if e.state == 2 && (next == 3 || next == 7 || next == 8) { valid = true }
    if e.state == 3 && (next == 4 || next == 8) { valid = true }
    if e.state == 4 && (next == 5 || next == 8) { valid = true }
    if e.state == 5 && (next == 6 || next == 8) { valid = true }
    if valid { e.state = next } else { e.invalid = e.invalid + 1 }
    return e
}
// In-memory identity classification only; the caller owns persistence and synchronization.
func classify_identity(Event[] records, Event candidate) int {
    if candidate.id <= 0 || candidate.sequence <= 0 { return 3 }
    i := 0
    for i < len(records) {
        prior := records[i]
        if prior.id == candidate.id {
            if prior.sequence == candidate.sequence && prior.request == candidate.request && prior.owner == candidate.owner { return 1 }
            return 2
        }
        i = i + 1
    }
    return 0
}
