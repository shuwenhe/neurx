#include "../../src/serving/native/resource_ledger.h"
#include <cassert>
int main() {
  ResourceLedger ledger;
  ResourceLedger::Identity identity{"a", "tenant-a", "shared-session", "lifecycle-a"};
  assert(ledger.acquire(identity, "session-reference", "MODEL_SESSION_REFERENCE"));
  auto record = ledger.get("session-reference");
  assert(record && record->identity.tenant == "tenant-a" && record->identity.session == "shared-session");
  assert(record->acquired_ns > 0 && record->released_ns == 0);
  assert(!ledger.acquire("a", "session-reference", "MODEL_SESSION_REFERENCE"));
  assert(!ledger.release("b", "session-reference"));
  assert(ledger.outstanding("a") == 1);
  assert(ledger.release("a", "session-reference"));
  assert(!ledger.release("a", "session-reference"));
  assert(!ledger.release("a", "missing"));
  assert(ledger.outstanding("a") == 0);
  record = ledger.get("session-reference");
  assert(record && record->released_ns >= record->acquired_ns);
}
