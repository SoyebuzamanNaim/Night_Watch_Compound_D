# Prompt 06 - Ordering, duplicates, gaps, and durable recovery

## Prerequisites

Use the validated events, repository transactions, pure feature/ledger/rule engine, and compiler contracts from Prompts 02-05. Read assumptions A1-A3 and the original specification's timing and error sections.

## Implement the session coordinator

1. Create one asynchronous dispatcher per session. Keep pending records keyed by `seq` and futures for all attached HTTP waiters. Do not use a global lock that serializes independent sessions. Hold the enqueue lock briefly; release it before awaiting a missing event or an AI provider.
2. On a duplicate delivery, compare the accepted canonical payload. An identical completed event replays its exact stored status and body, including the original explanation and facts. An identical in-flight delivery attaches to the same result. A different payload returns HTTP 409 with `PAYLOAD_MISMATCH`, without changing the original state. A processed sequence is not `STALE_SEQ`; a known abandoned slot is.
3. Buffer valid out-of-order events and apply contiguous sequence numbers. Use real monotonic elapsed time for the documented provisional gap policy. Do not confuse simulated `received_at` or event `ts` with real elapsed time. Later arrivals must not keep postponing a gap indefinitely.
4. On gap expiry, persist the skipped range and sequence progress before applying the next event. A late dropped event never changes balances, history, or rules. An HTTP 400 response does not create an accepted buffer slot and must not start a state mutation.
5. Apply each event transition and its cached result atomically. Commit before resolving the waiters. Update in-memory state only after commit, or roll it back/reload it on failure. If the commit outcome is uncertain, reread the event identity and committed status instead of repeating a debit.
6. Activate rule updates only at their proper sequence position. A failed compilation returning HTTP 422 consumes its sequence turn, follows the specified start/update failure semantics, and is persisted and replayed. A skipped update never becomes active.
7. Give every request a deadline at ingress. Queueing, gap waits, provider calls, and commit work share that deadline. Do not start work that knowingly cannot finish within the remaining budget. Bound database and provider waits; never return an invented success, ACK, or job identifier. Test transaction cancellation before commit and replay of a committed response after client disconnect. After a durable commit, do not reverse state by guessing whether the caller received the response.
8. Recover session rules, sequence progress, history, holds, and responses from the database after a process restart. Persist enough pending-event and gap information for recovery, or document and test how it is reconstructed. `SESSION_END` does not erase records needed to answer duplicates.

## Required tests

Create `tests/test_dispatcher.py` and `tests/test_recovery.py`. Use a controllable clock for deterministic gap unit tests, plus real-time integration checks. Cover:

- Events `[4, 3]` delivered concurrently, with a stagger of at most 100 ms.
- One missing slot and multiple missing slots.
- A late event returning `STALE_SEQ`.
- Concurrent duplicates with identical payloads and with different payloads.
- A rules update waiting behind a gap.
- A repeated HTTP 422 response.
- Two sessions containing the same account/customer identifier strings, with isolated state.
- Recovery at startup, commit failure, and an uncertain commit outcome.

Use real database integration tests to verify durable effects.

    python -m pytest -q tests/test_dispatcher.py tests/test_recovery.py

Prove that waiting for event 4 does not prevent event 3 from entering the buffer. Prove that no mutation is applied twice. Explain any valid workload that remains unsupported before claiming completion.

## Next

Continue to Prompt 07.

## Evidence, failure handling and continuation

Run the concrete commands from `APP_ROOT` after creating the named deliverables. Substitute only documented paths; never fabricate outputs. Record the actual command, result, environment, commit, and evidence paths in `evidence/test-ledger.jsonl` and `docs/handoff.md`. Fix failed tests and rerun the directly affected cases. Do not rewrite official expected answers to match a bug. A missing external credential blocks only the dependent live check; finish all independent local work first. Commit only before the official deadline, then continue to the next main prompt without another routine confirmation. Follow `AGENTS.md` and its freeze rule.
