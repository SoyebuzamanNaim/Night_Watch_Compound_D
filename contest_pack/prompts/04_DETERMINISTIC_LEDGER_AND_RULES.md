# Prompt 04 — Implement deterministic rules and bank state transitions

Continue in the existing Night Watch repository after prompt 03. Complete the work and proceed to the next numbered prompt without repeated approval questions for actions already authorized. This prompt defines work still to be implemented and tested; it is not evidence that an application exists.

## Prerequisite and inputs

Use the shared interfaces frozen in prompt 00, strict validated event models, and the completed feature layer. Read:

- `spec/SEMANTICS.md`, `spec/FEATURE_REGISTRY.json`, `spec/CONFORMANCE_MATRIX.md`, and `spec/ASSUMPTIONS.md`.
- `tests/OPERATOR_VECTORS.json` and `tests/SCENARIO_MATRIX.md`.
- `sources/Night_Watch_Rule_Language.pdf` §§1.1–1.6, pp. 3–6, and §1.8, p. 9.
- `sources/Night_Watch_Problem_Statement.pdf` §§8 and 10, pp. 11–14.

Check actual Asia/Dhaka time before code, commit or deployment changes. Under PS §4, no commits or redeploys after 22:00 on 10 December 2026. At/after that point preserve the submitted revision and report remaining work; do not treat optional testing as permission to mutate it.

## Objective and boundaries

Create a deterministic engine that consumes an already validated, correctly ordered event plus session state and compiled rules, and produces the response and atomic state-change plan. Reuse the existing interfaces rather than inventing a second state model. HTTP ordering, DB commit/recovery and English model-provider calls are integration boundaries handled by their assigned prompts.

Do not call Gemini/Groq from transaction decisions or explanations. The compiler produces AST; this engine interprets it. Human-readable explanations must be generated from actual matched rules, facts and pipeline outcomes.

## Concrete deliverables

### A. AST interpreter and rule result

Implement `app/rules.py` or the agreed equivalent. Support all ten operators plus nested all/any/not, with maximum valid input depth from the source contract. Every leaf is total: missing/null or unsuitable operand types return false except is_missing. Bool is not a number. Preserve exact string equality, NFC plus lowercase substring matching, empty-list/group behavior, and exact integer arithmetic.

Sort enabled rules by ascending priority then code-point id. Evaluate conditions against one pre-event fact snapshot. Record matched ids in evaluation order; stop only after a matching stop rule. Disabled rules are not evaluated and contribute no fact dependencies. An empty/nonmatching ruleset uses its default.

The supplied PDFs omit the exact multiple-match aggregation policy. Implement the recorded provisional severity policy `DECLINE > HOLD > APPROVE` and stable unique reasons, excluding NONE when substantive reasons exist, in one replaceable policy function. Mark its tests as assumption-dependent. Never describe this policy as an official rule until a recorded organizer clarification verifies it.

### B. Money, holds and freezes

Implement `app/ledger.py` or the agreed equivalent with exact integer available balances, open/closed reservations, frozen accounts, held-event metadata, per-Dhaka-date/hour capacity usage and session-local confirmed-fraud payees. Return a change plan or mutate only a detached transaction snapshot so the dispatcher/persistence layer can atomically commit state and response together.

Enforce this pipeline in order:

1. Incoming salary/remittance: credit even a frozen account; approve/NONE; no rules.
2. Frozen source: decline/ACCOUNT_FROZEN; no matched rules or actions.
3. Available balance below amount: decline/INSUFFICIENT_FUNDS; no matched rules or actions.
4. Compute all enabled-rule dependencies and evaluate the compiled rules.
5. If proposed HOLD exceeds this event's date/hour capacity, final APPROVE with only HOLD_CAPACITY_EXCEEDED; keep matched ids. Only final HOLD consumes capacity.
6. Final DECLINE plus any matched DECLINE requesting freeze produces exactly one FREEZE action for the source. Otherwise no action.
7. Apply exactly one financial effect and produce balance_after and a faithful explanation.

HOLD reserves the amount immediately. APPROVE debits once. DECLINE leaves money unchanged. INTERNAL approval immediately credits its known receiving account; an INTERNAL hold credits the receiver only after LEGIT resolution.

### C. Analyst verdicts and non-money events

For an open held event, FRAUD releases its reservation and LEGIT captures it without another sender debit. LEGIT on INTERNAL also credits the receiver once. Repeated verdicts and references to nonheld/already-resolved/missing/abandoned/future/non-money events have no money effect. A FRAUD verdict on a processed TRANSFER confirms its payee fraudulent irrespective of the original decision. Never refund an already approved payment merely because a later verdict calls it fraud.

Capacity is not restored by hold resolution. Freezes never clear that session. Plain non-money ACKs must retain their exact contract. Valid non-money events and early-declined money events still become history once the integration layer commits them.

Successful rules updates completely replace active rules but preserve history, balances, holds, freezes, capacity and payee knowledge. Expose correct transitions for real compiler failure: failed start retains config/accounts/default with no rules; failed update retains prior rules. A 422 consumes the slot and must be replayable by the idempotency layer. An undefined concept in a valid rule is missing, not a compiler failure.

### D. Response construction and tests

Implement one canonical response builder. Money events require balance_after and a faithful explanation; every valid non-money event gets plain ACK. Engine-reaching responses contain the full enabled dependency fact union from prompt 03, even after stop, and no event.* echo. Early pipeline returns may omit facts/use `{}`. Explanation content is not a literal fixture string requirement.

Do not put an idempotency cache inside the pure ledger if the agreed dispatcher already owns it. Instead ensure atomic state/response integration hooks are explicit, so the same committed event cannot be applied twice. Preserve session isolation at every key and API boundary.

Create the actual test modules named in the acceptance command. Use compiled AST fixtures with independent expected results; do not hardcode English Night 0 phrasing or account IDs into production code. The provided practice answers belong only in fixture-based tests.

## Acceptance commands and required evidence

Create these tests before invoking them:

```bash
python -m pytest -q tests/test_rule_operators.py tests/test_rule_evaluation.py tests/test_ledger.py tests/test_verdicts.py tests/test_capacity.py tests/test_rule_updates.py
```

Required assertions:

- Run all **66 hand-curated leaf vectors** and **eight condition vectors** from `tests/OPERATOR_VECTORS.json`; preserve independent expected values.
- Verify enabled sorting, tie ordering, nonmatching/matching stop rules, default and complete update behavior.
- Cover exact typing, missing `neq`/`not_in`, negated missing leaves, unknown feature missing, NFC Bengali, lowercase versus casefold, empty strings/lists/groups and large integers.
- Demonstrate the small monetary oracles in `tests/SCENARIO_MATRIX.md`: approve 60 from 100 leaves 40; hold/capture does not debit twice; fraud releases only an open reservation; internal receiver timing is exact.
- Demonstrate frozen-outgoing decline plus allowed incoming credit, capacity override preserving matched ids, capacity never restored, and Dhaka date/hour rollover.
- Demonstrate repeated verdicts cannot repeat effects and FRAUD identifies payees even on originally approved/declined transfers without inventing a refund.
- Verify all-enabled dependency facts, explanation presence/faithfulness, and correct response shape for all event categories.
- Verify failed-start and failed-update state behavior through a controlled compiler-failure boundary without a network call.
- Verify two sessions can share every non-session identifier without sharing balances, rules, holds, history, capacity or confirmed-fraud payees.

Run the feature/fact suite again only if changes affected its integration. Do not substitute pure-engine tests for later real concurrency, Supabase atomicity or public Render checks; explicitly label those gates as pending.

## Failure handling

If an oracle fails, investigate the source and implementation before changing expectations. If an ambiguity remains, implement the recorded provisional policy behind an isolated function, name the affected tests accordingly, and proceed with work that is specified. Do not add custom fraud rules, risk scoring, automatic account unfreezing, optional dashboards or Redis.

Do not swallow invariant violations and return fabricated successful responses. Use actual failures to find bugs before deployment. A provider issue is handled in the compiler prompt; it must not leak probabilistic transaction decisions into this layer.

## Evidence, commit and continuation

Save actual test commands/output, scenario coverage, tested revision and remaining risks in the shared evidence ledger. Report assumption-dependent coverage separately. Before the deadline, commit the deterministic engine and tests, then continue to the next numbered compiler/integration prompt. Do not announce the entire app as complete: ordering, persistence, real model latency and deployed HTTPS behavior still require their respective evidence.
