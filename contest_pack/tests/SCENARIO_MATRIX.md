# Independent scenario matrix

These are test designs and hand-derived expectations. The pack does not include a running application or claim that these tests passed. Construct events through explicit valid builders; do not let builders copy the engine's logic. Source abbreviations and policies are defined in `spec/SEMANTICS.md`.

## Small financial oracles

| ID | Setup and action | Independent expected outcome |
|---|---|---|
| LED-01 | Opening 100; no matching rules; outgoing 60 | APPROVE; available 40 |
| LED-02 | Opening 100; outgoing 101 | DECLINE/INSUFFICIENT_FUNDS; available 100; no matched rules/actions/facts |
| LED-03 | Opening 100; hold 30; then LEGIT | HOLD leaves 70; LEGIT leaves 70, not 40; hold closes |
| LED-04 | Opening 100; hold 30; then FRAUD | HOLD leaves 70; FRAUD restores 100; hold closes |
| LED-05 | Repeat either verdict with another valid seq | ACK; no second refund/debit/receiver credit |
| LED-06 | Sender 100, receiver 10; INTERNAL approved transfer 30 | Sender 70, receiver 40 |
| LED-07 | Sender 100, receiver 10; INTERNAL HOLD 30; LEGIT | First sender 70/receiver 10; then sender 70/receiver 40 |
| LED-08 | Same as LED-07, verdict FRAUD | Sender returns 100; receiver stays 10 |
| LED-09 | Approved transfer 30 from 100; later FRAUD verdict | Balance remains 70; payee becomes confirmed fraudulent; no refund |
| LED-10 | Declined transfer from 100; later FRAUD verdict | Balance remains 100; payee becomes confirmed fraudulent |
| LED-11 | Freeze-producing DECLINE from 100; later outgoing 20; incoming credit 15 | First 100 plus one FREEZE; second ACCOUNT_FROZEN/100; credit APPROVE/115 |
| LED-12 | FRAUD verdict references missing, future, abandoned, or non-money seq | ACK with no financial effect; no invented referenced transfer/payee |
| LED-13 | Large exact opening integer and one-unit debits | Exact integer differences preserved in JSON and persisted data |

## Hold capacity oracle

Capacity is one final hold per Dhaka date/hour. With opening balance 100 and a rule requesting HOLD:

1. Hold 30 at 23:10: available 70 and one capacity unit used.
2. Attempt hold 20 at 23:20: final APPROVE, reason only HOLD_CAPACITY_EXCEEDED, original matched ids preserved, available 50.
3. FRAUD resolves the first hold: available 80, hourly capacity remains used.
4. Attempt hold 5 at 23:30: final APPROVE/capacity-exceeded, available 75.
5. Attempt hold 5 at 00:01 on the next date: final HOLD, available 70 in a fresh date/hour bucket.

Add capacity-zero and final-DECLINE cases. A proposed HOLD that becomes APPROVE must not consume capacity, and a resolved hold must not make capacity reusable in the old bucket. PS §10.3, p. 14.

## Ordering and idempotency

| ID | Delivery pattern | Observable assertion |
|---|---|---|
| ORD-01 | Original Night 0, including wave order `[4,3]` with overlapping requests | Compare stored expected graded fields for all seven events; rule update sees both earlier logins |
| ORD-02 | Dispatch seq 4 first, then 3 and 2 inside 100 ms | Processing order remains 2,3,4; no STALE_SEQ; every waiter receives its own result |
| ORD-03 | Missing seq 2; buffer 3 | After configured gap timeout apply documented gap policy; later seq 2 returns STALE_SEQ |
| ORD-04 | Missing seq 2 and 3; buffer 4 | Under provisional policy, skip the contiguous gap together after one timer; label this assumption-dependent |
| ORD-05 | Buffer 4, then fill 2 but leave 3 absent | Timer/reset follows the explicitly selected policy; do not hide accidental per-request timer behavior |
| ORD-06 | Invalid seq 2 followed by valid seq 2 before gap expiry | Invalid event has no history/slot/state effect; valid event processes normally |
| IDEM-01 | Same transfer delivered twice sequentially | Identical status/body; one debit and one historical event |
| IDEM-02 | Same transfer delivered concurrently many times | All callers get original result; one debit/reservation/freeze and one history row |
| IDEM-03 | Duplicate old transfer after update, verdict and later transactions | Original balance_after, reasons, facts, explanation and status are replayed |
| IDEM-04 | Same seq but different amount, boolean/string type, or list order | PAYLOAD_MISMATCH; original state/result stays unchanged |
| IDEM-05 | Equivalent object keys reordered | Canonical structural identity treats it as same payload, under recorded comparison policy |
| IDEM-06 | Duplicate failed compile after later successful update | Same cached 422; does not reactivate/recompile or mutate rules |
| CON-01 | Two seq-ordered withdrawals of 60 against 100 dispatched concurrently | First APPROVE leaves 40; second INSUFFICIENT_FUNDS leaves 40; never negative |
| CON-02 | Thirty mixed requests across independent sessions | Sessions do not block on a global ordering lock; each remains correct and within request deadline |
| CON-03 | Earlier request arrives while a higher request is waiting on a gap | Earlier request is admitted; no lock-induced deadlock or erroneous timeout |

Use real concurrent HTTP requests for ordering/concurrency acceptance. A sequential call loop or synchronous test client is insufficient evidence for these rows. Keep simulated `ts`/`received_at` distinct from actual dispatch timestamps.

## Features and returned facts

Create a hand-reasoned case for every one of the 49 registry features. For each window family, cover exact lower boundary, one second outside, and current-event inclusion/exclusion. Use independent expected values, not an expected-value function copied from the feature implementation.

| ID | Setup | Expected distinction |
|---|---|---|
| FEAT-01 | An otherwise qualifying event is exactly W minutes earlier vs W minutes and one second earlier | First included, second excluded |
| FEAT-02 | Present grouping key but no eligible history vs absent key | Zero/null according to measure for present key; always missing/null for absent key |
| FEAT-03 | Current eligible card event with no history | card_max_120m equals current amount; card_max_30m is null; card_30m is zero |
| FEAT-04 | Earlier transfer memo `"old"`, latest transfer memo absent/null | last_memo is null, not `"old"` |
| FEAT-05 | Earlier relevant event 119 seconds ago | minutes-since is 1 |
| FEAT-06 | First-seen date yesterday; current event one minute after midnight | first_seen_days is 1 even if elapsed time since midnight is small |
| FEAT-07 | Average monthly outgoing 0, current amount 7 | percentage fact is 700, without divide-by-zero |
| FEAT-08 | Failed logins before update; new rule begins reading failed_logins_45m | All qualifying earlier failures count |
| FEAT-09 | Earlier outgoing events were declined for funds, frozen account, or rules | They still contribute to relevant outgoing history features |
| FEAT-10 | Earlier invalid, duplicate or abandoned event | It contributes no history count/sum |
| FEAT-11 | Enabled first rule matches and stops; enabled later rule reads another feature | Both referenced known features appear in facts |
| FEAT-12 | Disabled-only feature reference and event.amount reference | Neither disabled feature nor event.amount is echoed in facts |
| FEAT-13 | Unsupported 17-minute outgoing count mentioned in valid English | Unknown/missing; no closest-window substitution; no whole-ruleset failure solely for this |
| FEAT-14 | Different customer/card/device/account/payee keys | Each feature follows its specified key; do not reuse one generic account partition |
| FEAT-15 | Same payee receives from multiple source accounts | Distinct sender count, with the registry's exact window and current inclusion |
| FEAT-16 | Same merchant/card but different customer/session | Grouping follows the feature definition within the session; no cross-session leakage |

## Rule and compiler cases

Run all hand-curated vectors in `tests/OPERATOR_VECTORS.json`. Separately test sorting ties by code-point id, disabled rules, nonmatching stop rules, matched stop rules, no-match default, empty enabled-rule set, unknown facts inside `not`, and dependencies inside nested groups.

Create independently phrased English rules with outcome first/last, synonymous threshold wording allowed by RL §1.7, nested groups up to the permitted depth, quoted Bangla text, quoted strings that look numeric, empty arrays, and unsupported feature concepts. Assert the exact AST and resulting decision/facts. Do not derive expected AST by asking the same compiler/model under test.

For multiple matching outcomes and reason deduplication, label assertions `ASSUMPTION` until organizer confirmation. Maintain a minimal fixture that differentiates first-match, last-match and severity aggregation so a clarified policy can be changed without rewriting the whole suite.

Compile failure tests must distinguish:

- Start failure: accounts/config/default survive; sequence is consumed; default governs engine-reaching events.
- Update failure: old rules remain active; history and balances survive; sequence is consumed.
- Undefined concept: compilation succeeds to a missing-fact leaf.
- Provider timeout/outage: the bounded Gemini-to-Groq plan respects the request's remaining time; no request performs unbounded retry/backoff.

## Persistence, isolation and external smoke tests

Restart after a committed approval, hold, freeze, update and verdict. Replay the old request and issue a new one: balances, active rules, open/closed holds, known fraudulent payees, capacity use, sequence state and response identity must survive. Exercise a crash/failure between planning and DB commit; either the full atomic state/result is present or none is, never a half-applied transfer.

Use two sessions with the same account/customer/payee/device/card identifiers but different opening balances/rules. Alter state in one and prove the other's facts, money, fraud flags, capacity and duplicate cache remain unchanged.

On the actual Render URL, check public health, a fresh isolated practice session, correct status/content type, ordering wave, and concurrent requests. Supabase evidence must include a real connection, migrations and atomic state writes. Report provider-mocked tests separately from real compiler API latency/rate-limit tests. Do not reset or overwrite evaluation sessions when running smoke tests.

## Evidence and stop condition

Every scenario needs an implementation test reference and observed result, or a visible `NOT RUN/BLOCKED` reason. Record maximum observed end-to-end latency as well as percentiles: an acceptable average cannot excuse a request over 8 seconds. Never call a static source review an application pass.

Freeze commits and redeploys by 22:00 Asia/Dhaka on 10 December 2026 under PS §4. After the freeze, observe the submitted service and preserve evidence; do not change behavior or redeploy to fix optional tests. Keep the concrete blocked/failed cases in the handoff.
