# Night Watch semantic contract

This is a source-grounded implementation contract, not a claim that the application is already built or tested. Page numbers below are the PDF's printed page numbers. The originals remain in `sources/`.

## Source hierarchy and unresolved details

The primary sources are `sources/Night_Watch_Problem_Statement.pdf` (PS) and `sources/Night_Watch_Rule_Language.pdf` (RL). Apply an explicit organizer clarification ahead of an assumption and record its provenance in `spec/ASSUMPTIONS.md`. Do not silently change rules to make a test pass.

The supplied documents do **not** completely specify how several matched rules combine their decisions/reasons, nor exactly how the gap timer skips several absent sequence positions. The selected implementation assumptions are provisional:

1. Final decision severity is `DECLINE > HOLD > APPROVE` over matching rules; use the ruleset default only when no rules match.
2. Reasons are stable unique reasons in matching-rule evaluation order. Remove `NONE` when a substantive fraud reason is present; use `["NONE"]` otherwise.
3. A real monotonic timer starts when the first buffered higher sequence reveals the current gap. After 1500 ms, abandon the missing contiguous positions before the smallest buffered sequence and resume there. If filling that gap exposes another gap, start a new gap timer. Do not use simulated `received_at` as elapsed wall time.

These choices are **not stated official semantics**. Keep them in small replaceable policy functions, test them under assumption-labelled test names, and retain organizer questions in `spec/ASSUMPTIONS.md`. No claim of hidden-test correctness may rest on an undisclosed assumption.

## Wire events and validation

The public service exposes `GET /health` with HTTP 200 and `{"status":"ok"}`, and `POST /decide` for all 15 event types. Every response is synchronous. Every `/decide` request, including ordering waits and English compilation, must finish within 8 seconds. PS §§5–7, pp. 6–10.

An envelope requires `session_id` string, positive integer `seq`, recognized string `type`, `ts`, and `received_at`. Timestamps follow `YYYY-MM-DDTHH:MM:SS+06:00`, including real calendar/time validity. `received_at` must not precede `ts`. Valid `ts` increases with sequence; arrival order can differ. Do not reject a buffered request because its timestamp exceeds the last-arriving request's timestamp. PS §7.2, p. 8.

Use strict types. Python booleans must never pass an integer field check. Money is positive whole Taka; never use floating-point arithmetic or coerce numeric strings. `counterparty.first_seen` is a required key whose value may be null, unlike ordinary required fields. `memo` is optional and may be null; an empty string is present. Rule sets are guaranteed well formed and may intentionally mention an undefined concept. PS §§7–8, pp. 8–12; RL §§1.2–1.5, pp. 4–5.

One invalid test event has one defect. Preserve exact error status and code. A 400 changes no state, reserves no slot, creates no history, and must not prevent a later valid delivery of the same seq. Do not use FastAPI's default 422 validation response for invalid event envelopes: map the contest's specified 400/409 errors explicitly. `422 COMPILATION_FAILED` is reserved for English compilation of a valid start/update. PS §8.4, p. 12.

## Sequence, concurrency, and idempotency

Every session is a fully isolated night. Sequence one is `SESSION_START`, delivered alone; the grader waits for its response. Several sessions and around 30 requests can run concurrently. PS §6, p. 7.

Use `(session_id, seq)` as identity. A duplicate gets exactly the HTTP status and response body first stored for that sequence, even after a rules update, verdict, freeze, or later balance change. A pending duplicate joins the same in-flight completion rather than running a second debit. A different payload for an occupied sequence gets 409 `PAYLOAD_MISMATCH`. A late delivery for a position already abandoned gets 409 `STALE_SEQ`. Preserve the distinction between missing, pending, completed, invalid, and abandoned positions. PS §§6 and 8.4, pp. 7 and 12.

Do not hold a blocking per-session lock while waiting for an earlier request: it would prevent that earlier request from entering. Buffer requests under short critical sections and have one ordered processor per session. Different sessions can proceed independently. Persist sequence advancement, monetary state changes, idempotency identity and final response atomically. A restart must recover committed state without applying a debit twice.

Canonical payload comparison must preserve JSON types and array order and ignore JSON object key order. The impact of unrecognized extra fields on payload identity is not explicitly defined: record the chosen policy in `spec/ASSUMPTIONS.md`. Keep original payload data separate from projected business fields. Do not accidentally equate boolean `true` with integer `1` in a canonicalizer.

`SESSION_END` receives an ACK. Retain sufficient response and sequence state for later duplicate/stale checks; do not destroy idempotency records merely because the session ended.

## English compilation and active rules

Compile rule text to a small AST, not executable Python/SQL. `when` is a leaf `{fact, op, value}`, an `all` array, an `any` array, or a `not` child. Outcomes contain decision, reason and optional freeze, plus a required stop flag. Keep input metadata `id`, `priority`, and `enabled`. No model may decide transaction outcomes directly. RL §§1.1–1.7, pp. 3–8.

Only `SESSION_START` and `RULES_UPDATE` need compilation. Compile immutable AST plus the union of referenced facts for enabled rules. An update is a complete replacement, never a merge with old rules. Compilation cache identity must cover the complete relevant ruleset content and compiler/catalog version; a reused version label alone is insufficient. Ruleset compilation must fit the request's remaining deadline. Do not launch a slow fallback after the 8-second budget is already exhausted.

A text describing an undefined feature, such as an unsupported window or an undefined risk score, is valid input. Represent that leaf as an explicit unknown fact, preserve its operator/value/grouping, and let it resolve to missing. **This alone is not a compilation failure.** Do not substitute a nearby known feature. RL §§1.4–1.6, pp. 5–6.

True compilation failure gives 422 `{"error":"COMPILATION_FAILED"}` and consumes the event's seq. Duplicates replay that response. A failed start still creates the night, account/config state and the received default, with no active compiled rules. A failed update retains the old ruleset. Do not partially activate successfully translated rules from a failed full update. RL §1.8, p. 9.

## Event-field ambiguity

RL §1.5 (p. 5) says `event.<path>` can read any field of the current event. RL §2 (pp. 9–11) describes the keyword table as exhaustive, and PS §7.2 (p. 8) says to ignore fields not listed in that document. Some features name event/type combinations where the measurement/key is normally absent, such as `f.cust_amt_60m` including logins and `f.dev_big_60m` including MFS cash-outs.

Do not hide this tension. The registry records the **36 explicitly listed event keywords**. The provisional safe catalog policy is to make genuinely undefined rule concepts/paths missing, keep raw payload for transport identity, and never invent or coerce a missing feature key. Preserve the literal type lists in the feature registry, even where an ordinary valid event contributes nothing. Obtain organizer clarification about unlisted fields before treating raw extras as rule facts. This policy is an assumption, not a direct quote of a fully resolved specification.

## Operators and conditions

Every condition returns true or false; no third truth value and no exception. RL §§1.3–1.4, pp. 4–5.

| Operator/form | Exact behavior |
|---|---|
| `eq`, `neq` | Compare only suitable same-type JSON values. String comparison is exact, case-sensitive, without trimming. A type mismatch makes both operators false. |
| `gt`, `gte`, `lt`, `lte` | Numeric comparisons with integer values; bool is not a number. Use exact integer arithmetic. |
| `in`, `not_in` | Operand must be an array. An element of another type never equals the fact. Empty `in` is false; empty `not_in` is true for a present suitable fact. |
| `contains_any` | Fact must be a string and operand an array of strings. NFC-normalize and lowercase both sides, then test substrings. An empty list is false; an empty-string element matches any present string. Use lowercase, not casefold. |
| `is_missing` | True for absent or null fact. Operand is ignored. |
| All other leaves on missing/null | False, including `neq` and `not_in`. |
| `all` | Every child true; empty array is true. |
| `any` | At least one child true; empty array is false. |
| `not` | Negate the entire child's boolean result, including a false missing-fact leaf. |

Rule numbers and numeric facts may exceed 32 bits. Preserve JSON integers exactly across decoding, AST validation, DB persistence and encoding. The supplied operator vectors include larger exact integers to catch accidental float conversion. `tests/OPERATOR_VECTORS.json` is an independent hand-curated oracle; never regenerate its expected outputs from the implementation.

## Feature history and dependencies

`spec/FEATURE_REGISTRY.json` contains all **49 expanded `f.*` features**, **eight built-ins**, and the 36 explicit event-field names. The catalog has 39 feature rows: replace three parameterized rows with 4, 5 and 4 windows to obtain `39 - 3 + 4 + 5 + 4 = 49`. RL §2, pp. 11–15.

History is every valid, nonduplicate processed event in the same session, in seq order, regardless of its decision. This includes money events declined by frozen-account or insufficient-funds checks. It excludes invalid events, duplicates, abandoned slots and events still waiting in a buffer. A new rule sees history from before its update; never start a feature counter only when it is first referenced. RL §1.6, p. 6.

Use event `ts` for all feature windows. Both ends are inclusive. Match the exact stated account/customer/card/device/payee key. A missing current key produces null, while no eligible records for a present key produces the feature's defined empty value. Count/sum/distinct-count use zero; max/latest/minutes-since generally use null. The current event is included only where explicitly marked and only once. Compute its excluded-current facts before adding it to historical state.

For latest-value features, first choose the latest eligible event, then read its field. If that field is missing/null, return null; do not fall back to an older event with a value. For minutes-since, use floor of elapsed seconds divided by 60. `first_seen_days` instead uses Dhaka calendar dates. Distinct-value calculations retain JSON type distinctions.

The `facts` response is the union of **all known built-ins and features referenced by enabled live rules**, even if rules did not match or an earlier match stopped execution. Values missing for this event are JSON null. Do not echo `event.*` fields, disabled-rule-only dependencies, or unused features. Unknown names may be omitted or echoed null and are not graded. Bypassed rule-engine responses may omit facts or use `{}`. PS §8.2, p. 11.

## Rule evaluation and financial pipeline

Sort enabled rules by ascending `(priority, id)` with code-point string order. Append every matched id in evaluation order. Apply stop only when that rule matches. Use the provisional aggregation policy above until clarified. RL §1.2, p. 4.

The official pipeline is ordered and must remain so. PS §10, pp. 13–14:

1. **Incoming money:** credit SALARY_CREDIT/REMITTANCE_IN, even into a frozen account; approve with `["NONE"]`; no rules.
2. **Frozen source:** decline with `["ACCOUNT_FROZEN"]`, empty matched rules/actions.
3. **Insufficient available funds:** decline with `["INSUFFICIENT_FUNDS"]`, empty matched rules/actions.
4. **Rules:** compute referenced facts from pre-event state and evaluate live rules.
5. **Capacity:** if the result is HOLD and this event's Dhaka date/hour bucket has exhausted capacity, change to APPROVE and replace reasons with `["HOLD_CAPACITY_EXCEEDED"]`. Keep matched ids. Only final HOLD uses capacity.
6. **Freeze:** only a final DECLINE plus at least one matched DECLINE rule requesting freeze produces one FREEZE action and freezes this source account.
7. **Apply/store:** apply exactly one debit, reservation or no-money change, set `balance_after`, and store the response atomically with state.

Available balance is opening balance plus credits minus approved debits and open reserved holds. HOLD lowers available balance immediately. DECLINE does not. Incoming credits bypass freeze and funds checks. APPROVE on INTERNAL transfer also credits the receiving in-night account immediately. An INTERNAL HOLD credits the receiver only upon a later LEGIT verdict.

An open held payment resolves once: FRAUD releases the sender reservation; LEGIT captures it without a second sender debit and credits an internal receiver. Already resolved/nonheld/missing/abandoned/future/non-money references have no financial effect. Do not reject a syntactically valid future reference simply because the ordinary field description calls it earlier; PS §10.4 explicitly covers this no-effect case. FRAUD on a processed transfer also marks its payee confirmed fraudulent, regardless of that transfer's original decision. Repeated verdicts cannot refund or credit twice. Capacity never returns after resolution. Freezes cannot be undone that night.

## Responses, evidence and deadline

Non-money valid events return the plain ACK: `decision=ACK`, `reason_codes=["NONE"]`, `matched_rules=[]`, `actions=[]`. Money responses include exact integer `balance_after` and a faithful human-readable `explanation`; explanation wording is not scored. Do not compare explanation text byte for byte to the practice fixture. Arrays such as reasons, matched ids and actions remain order-sensitive. PS §8, pp. 11–12.

Night 0 is a practice fixture, not hidden-test coverage. Dispatch its out-of-order block according to `waves[].order` (`[4,3]`), rather than blindly iterating the sequence-sorted deliveries array. Never embed fixture answers or accounts into business logic. PS §14, p. 16; `sources/Night_Watch_Night_0.json`.

Produce actual command outputs and observed results, labelled passed/failed/blocked. A plan, mock response, or registry inspection is not an application test. No commit or redeploy after **10 December 2026 at 22:00 Asia/Dhaka** under the supplied problem statement. Before mutations, check the real local time; after that point preserve the submitted revision and perform only permitted observation. PS §4, p. 6. Runtime uptime planning and conflicting published end dates belong in `spec/ASSUMPTIONS.md` and deployment guidance.
