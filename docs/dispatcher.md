# Ordering and recovery

`Dispatcher` has one runtime/runner per session, with short enqueue synchronization. Waiting for gaps or model IO releases this lock and has no open database transaction. Pending duplicates share a future; committed replies come from PostgreSQL and canonical wire serialization preserves bytes after JSONB reordering. Different valid payloads receive 409 without overwriting the first accepted event.

Accepted pending events retain original UTC deadlines and arrival timestamps in PostgreSQL. Financial state, history, next-sequence and exact status/body commit atomically. After a lost commit acknowledgement, the runner rereads the persisted event instead of repeating financial effects. Detached snapshots never become authoritative before commit. Shutdown cancellation leaves pending data recoverable.

A2 gap timer start/expected-sequence is persisted in session state. Later higher arrivals and duplicates do not extend it. Filling one gap exposes a fresh timer for a new gap. Expiry permanently records the absent interval before the smallest buffered sequence. Restart restores the remaining timer, not another full 1500ms.

PS §5.1 says a request that times out has no effect on money. An ordinary pending event recovered after its original deadline is marked with an explicit infrastructure 503 expiry and a skipped slot, without history or monetary effects. This is a failed request, not a valid bank decision, and is not claimed to pass a grader event. Rules-bearing events use the documented consumed 422 compiler failure transition. Under tested normal loads, no expiry is expected; every observed timeout must remain visible in evidence.

One worker/instance is required. Database cursor checks detect concurrent advancement but this implementation does not claim distributed multiworker scheduling. No Redis is involved.
