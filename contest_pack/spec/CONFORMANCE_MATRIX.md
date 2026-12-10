# Conformance matrix

This matrix is a coverage obligation. It is not a test-pass report. `PS` means `sources/Night_Watch_Problem_Statement.pdf`; `RL` means `sources/Night_Watch_Rule_Language.pdf`. Maintain test/evidence links for each row as implementation proceeds.

## All 15 event types

All types require the envelope (`session_id`, `seq`, `type`, `ts`, `received_at`). Every customer block requires the fields in PS §7.5. Treat memo as the only listed optional event field and `counterparty.first_seen` as a required nullable key. PS §§7.2–7.7, pp. 8–10.

| Type | Additional required fields | State/effect | Response contract |
|---|---|---|---|
| SESSION_START | config: night_start, night_end, hold_capacity_per_hour, gap_timeout_ms, accounts, rules | Initialize isolated balances/config; compile rules | Plain ACK; 422 only for actual compilation failure |
| SESSION_END | None | Finish ordered event; preserve replay state | Plain ACK |
| RULES_UPDATE | rules | Complete replacement after successful compile; retain all history | Plain ACK; failed compile returns cached 422 and retains old rules |
| LOGIN | customer, device_id, geo, success | History; failed/successful login features | Plain ACK |
| DEVICE_CHANGE | customer, old_device_id, new_device_id | History; latest device and elapsed-time features | Plain ACK |
| SIM_SWAP | customer | History; SIM elapsed-time feature | Plain ACK |
| PASSWORD_RESET | customer, device_id, method | History; latest method and elapsed-time feature | Plain ACK |
| BENEFICIARY_ADD | customer, beneficiary(account_id, bank, name) | History keyed by customer and payee | Plain ACK |
| TRANSFER | customer, account_id, amount, rail, device_id, geo, counterparty(account_id, bank, name, first_seen); memo optional | Outgoing pipeline; INTERNAL receiver effects | APPROVE/HOLD/DECLINE plus balance/explanation |
| MFS_CASHOUT | customer, account_id, amount, agent_id, geo; memo optional | Outgoing pipeline; cash-out features | APPROVE/HOLD/DECLINE plus balance/explanation |
| CARD_TXN | customer, account_id, amount, card_id, merchant(id, category, country), entry_mode | Outgoing pipeline; card features | APPROVE/HOLD/DECLINE plus balance/explanation |
| BILL_PAY | customer, account_id, amount, biller_category | Outgoing pipeline; bill/outgoing features | APPROVE/HOLD/DECLINE plus balance/explanation |
| SALARY_CREDIT | customer, account_id, amount, source | Credit immediately, including frozen accounts | APPROVE, NONE, balance/explanation; no rule execution |
| REMITTANCE_IN | customer, account_id, amount, source_country | Credit immediately, including frozen accounts | APPROVE, NONE, balance/explanation; no rule execution |
| ANALYST_VERDICT | ref_seq, verdict | Resolve open HOLD once; FRAUD transfer identifies payee | Plain ACK |

## Status and error coverage

PS §§5.1 and 8.4, pp. 6 and 12; RL §1.8, p. 9.

| HTTP | Code/body | Required test evidence |
|---:|---|---|
| 200 | `{"status":"ok"}` on health | Public HTTPS health matches exact route/body and readiness budget |
| 200 | Valid ACK or money response | All 15 event types, exact field values/order where graded |
| 400 | MALFORMED_JSON | Broken JSON and a valid non-object JSON body; no mutation |
| 400 | MISSING_FIELD | Missing required key; ordinary required key null; nullable exceptions accepted |
| 400 | INVALID_FIELD | Wrong strict type; bool-as-int; non-positive/non-integer amount; bad enum/date/timestamp |
| 400 | UNKNOWN_TYPE | Unknown event type with otherwise valid envelope |
| 400 | UNKNOWN_SESSION | Valid non-start event for a new session |
| 400 | UNKNOWN_ACCOUNT | Unknown outgoing/incoming source or INTERNAL receiver |
| 409 | PAYLOAD_MISMATCH | Same session/seq, different typed payload; original result/state preserved |
| 409 | STALE_SEQ | Late delivery for an abandoned slot; no history/state mutation |
| 422 | COMPILATION_FAILED | Actual translator failure on start/update; slot consumed; duplicate replays; required fallback state |

Do not manufacture extra status codes on grader routes. In particular, schema validation should not leak the framework's generic 422 response. Invalid 400 requests do not occupy seq; a later valid event with the same seq must work.

## Semantic coverage by scoring dimension

Marks are from PS §11, p. 14. Passing this matrix does not guarantee the hidden score.

| Dimension / marks | Required semantic coverage | Suggested evidence/tests |
|---|---|---|
| Facts & features / 18 | All 49 features; eight built-ins; 36 explicit event-field names; missing values; exact types; windows/key/filter/current-inclusion; latest-null behavior; all enabled dependencies even after stop; no event.* echo | `tests/test_feature_registry.py`, `tests/test_feature_boundaries.py`, `tests/test_facts_contract.py` |
| Rule engine / 14 | Ten operators; all/any/not; strict typing; empty groups/lists; sorted priorities/code-point ids; disabled rules; stop; default; full update; unknown concept missing; compiler paraphrases | `tests/test_rule_operators.py`, `tests/test_rule_evaluation.py`, `tests/test_rule_updates.py`, compiler tests |
| Concurrency / 12 | Same-account bursts cannot overspend; pending duplicate executes once; independent sessions progress; update ordering; lock does not block missing earlier arrivals | Real concurrent HTTP tests and atomic DB integration evidence |
| Out-of-order / 12 | Actual Night 0 `[4,3]` wave; reversed batches; permanent gaps; stale arrivals; 1500 ms timer; per-request 8-second ceiling | `tests/test_dispatcher_ordering.py`; gap assumption explicitly labelled |
| Consequences / 12 | Exact official decisions; no invented fraud heuristic; held/declined legitimate payments carry cost; adaptive later events use actual prior state | Complete scenario replay and faithful decision traces; do not claim official hidden Taka score |
| Ledger / 10 | Credit/debit/reserve; insufficient funds; INTERNAL approval/capture/refund; freeze; final-HOLD capacity; duplicate verdicts; no double effects | `tests/test_ledger.py`, `tests/test_verdicts.py`, `tests/test_capacity.py` |
| Idempotency / 9 | Original status/body replay after state/rules change; same key pending/completed; mismatched payload; cached 422; restart replays | `tests/test_idempotency.py`, persistence/restart integration |
| Validation / 7 | All required fields/types/enums; exact 400/409 mapping; 400 does not consume slot; ignored extras handled under recorded policy | `tests/test_validation.py` |
| Isolation / 6 | All state keyed by session: balances, history, rules, reservations, capacity, fraud payees, sequence and idempotency | Two sessions sharing every non-session identifier with divergent outcomes |

## Cross-cutting invariants

| ID | Invariant | Source |
|---|---|---|
| H-01 | History includes every valid processed event regardless of decision; excludes duplicates/invalid/lost/unprocessed | RL §1.6, p. 6 |
| H-02 | A new feature reads events preceding its first rules update | RL §1.6, p. 6 |
| F-01 | Facts include enabled-rule dependencies even if that rule never executes because of an earlier stop | PS §8.2, p. 11 |
| F-02 | Early pipeline returns do not evaluate/return rule facts; their valid events still enter history | PS §10.2, p. 13; RL §1.6, p. 6 |
| F-03 | Missing group key is null, distinct from no records for present key | RL §1.6, p. 6 |
| L-01 | Credit precedes frozen/funds/rule checks | PS §10.2, p. 13 |
| L-02 | Capacity override changes decision/reasons but preserves matched rules | PS §10.2, p. 13 |
| L-03 | Capacity is not restored by verdict resolution | PS §10.3, p. 14 |
| L-04 | Freeze only follows final DECLINE and matched DECLINE freeze request | PS §10.2, p. 13 |
| L-05 | FRAUD verdict confirms transfer payee regardless of original decision; no unwarranted refund | PS §10.4, p. 14 |
| R-01 | Unknown keyword/window is missing, not a fabricated feature or automatic compile failure | RL §§1.4–1.6, pp. 5–6 |
| R-02 | Failed start/update 422 occupies seq and has specified state behavior | RL §1.8, p. 9 |
| A-01 | Multiple-match aggregation remains a documented assumption until organizer clarification | Gap in supplied RL §1.2 / PS §10.2 |
| A-02 | Gap start/reset/contiguous-skip policy remains a documented assumption | PS §§6.2 and 7.7 state duration, not full algorithm |
| A-03 | Extra event fields versus general dotted paths remain a documented ambiguity | PS §7.2; RL §§1.5 and 2 |

## Evidence rules

Record the test command, exact tested commit, timestamp/timezone, outcome, meaningful excerpts and failure details. Distinguish mock-only tests from actual external-provider, Supabase and public Render checks. Do not turn a missing test into a pass, or overwrite failing expected values with implementation output. The completed evidence must identify any scenario not run before the submission freeze.
