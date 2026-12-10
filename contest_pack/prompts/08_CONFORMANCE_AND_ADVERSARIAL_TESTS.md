# Prompt 08 - Complete conformance and adversarial tests

## Inputs

Read `spec/CONFORMANCE_MATRIX.md`, `spec/FEATURE_REGISTRY.json`, `tests/OPERATOR_VECTORS.json`, `tests/SCENARIO_MATRIX.md`, `tests/COMPILER_SCENARIOS.md`, and the original specifications.

## Work and acceptance

1. Map each specification requirement to an actual test and report. Represent all 49 features, 8 built-in facts, 10 operators, 15 event types, and nine scoring dimensions. Derive coverage from the registry instead of guessing a test count.
2. Derive expected values independently. Include equality at boundaries; times just inside and outside inclusive windows; a missing group key; empty history; current-event inclusion and exclusion; the latest-memo null behaviour; floored minute differences; and calendar differences in Dhaka time. Do not use production feature code to generate expected answers.
3. Run the supplied operator vectors through the real interpreter. Cover the distinction between booleans and numbers, missing operands making `neq` and `not_in` false, `not(false)` being true, empty groups and lists, Unicode NFC plus lowercase substring matching, and an empty needle. Do not invent regex operators.
4. Cover ledger scenarios: insufficient funds, competing debits, a held internal transfer later receiving LEGIT, release after FRAUD, the same verdict applied twice, FRAUD confirmation of a payee even when the original transaction was not held, credit to a frozen account, hold capacity that is never restored, and hour rollover.
5. Cover facts: references from every enabled rule, including unmatched rules and rules after a stop; exclusion of `event.*` fields; exclusion of facts referenced only by disabled rules; null for a missing fact; a feature first introduced by an update seeing earlier history; valid declined events counting as history; and invalid events and duplicates not adding history.
6. Cover ordering and identity: isolation between sessions containing the same identifier strings, shuffled arrival waves, dropped and late events, concurrent duplicates, payload mismatch, an invalid event followed by a valid event at the same sequence, ordered rule updates, and duplicates after session end and process restart.
7. Add property or metamorphic tests when they check an independent invariant. Duplicate delivery must leave balances, capacity, and history unchanged. Interleaving independent sessions must not change their results. Allowed arrival permutations that recover the same event sequence must produce the same results. Internal transfers must conserve the relevant combined available/reserved/final amounts, accounting for documented external flows. State each invariant precisely; avoid conservation claims that ignore external debits or credits.
8. Record tests that depend on assumptions separately. Passing a provisional-policy test does not confirm the organizers' intended semantics. Review failure paths, timing behaviour, and races in addition to coverage percentages.

## Commands

    python -m pytest -q
    python -m compileall -q app

Run the configured linter and include real Postgres integration tests. Report the actual passed, failed, and skipped counts. Do not silently skip required tests. Label tests that mock an AI provider. Fix concrete bugs, rerun the directly affected cases, then run one integrated gate.

## Next

Continue to Prompt 09.

## Evidence, failure handling and continuation

Run the concrete commands from `APP_ROOT` after creating the named deliverables. Substitute only documented paths; never fabricate outputs. Record the actual command, result, environment, commit, and evidence paths in `evidence/test-ledger.jsonl` and `docs/handoff.md`. Fix failed tests and rerun the directly affected cases. Do not rewrite official expected answers to match a bug. A missing external credential blocks only the dependent live check; finish all independent local work first. Commit only before the official deadline, then continue to the next main prompt without another routine confirmation. Follow `AGENTS.md` and its freeze rule.
