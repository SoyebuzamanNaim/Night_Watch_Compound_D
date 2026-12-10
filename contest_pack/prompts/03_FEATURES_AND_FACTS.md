# Prompt 03 — Implement the complete feature and fact layer

You are implementing the confirmed Night Watch backend. Complete this prompt in the existing repository, then continue to the next numbered prompt without asking for routine permission again. This prompt is an implementation instruction; the prompt pack itself is not a completed application.

## Prerequisite and inputs

Read the repository's `AGENTS.md`, the architecture/interfaces frozen by prompt 00, and the completed validation/model work from earlier prompts. Preserve work already completed. Use the confirmed Python/FastAPI, Supabase and Render Free stack; Gemini primary/Groq fallback is reserved for English compilation and is not part of feature evaluation.

Read these sources before coding:

- `spec/FEATURE_REGISTRY.json`: 49 expanded history features, eight built-ins, 36 explicit event-field keywords, source pages, exact grouping/filter/window/current-inclusion definitions.
- `spec/SEMANTICS.md` and `spec/ASSUMPTIONS.md`: official rules versus provisional policies.
- `spec/CONFORMANCE_MATRIX.md` and `tests/SCENARIO_MATRIX.md`.
- `sources/Night_Watch_Rule_Language.pdf`, especially §§1.4–1.6 and the entire keyword table, pp. 5–6 and 10–15.
- `sources/Night_Watch_Problem_Statement.pdf`, especially §8.2 and §10, pp. 11–14.

Check actual time in Asia/Dhaka before mutations. Under the supplied problem statement, after 22:00 on 10 December 2026, stop code changes, commits and redeploys and preserve the submitted revision. Before that deadline, continue authorized reversible implementation autonomously.

## Objective

Implement a deterministic, complete fact layer that evaluates every catalog keyword from validated current-event data and this session's ordered history. No network, model call, database query per fact, or hardcoded Night 0 answer belongs inside this layer. A transaction should compute a coherent snapshot of all requested facts before its own financial/history effects.

## Concrete deliverables

1. Implement `app/features.py` or the exact equivalent agreed in prompt 00. Expose the agreed fact-resolution interface and a missing-value sentinel distinct from a present empty string, zero or false. Use exact integer arithmetic and strict type comparisons; bool must not equal numeric 0/1.
2. Implement a single source-of-truth registry covering exactly 49 known `f.*` features and eight built-ins. Load the supplied registry as project data or transcribe it into typed code with a coverage assertion against the JSON. Do not duplicate definitions in multiple handwritten switch statements.
3. Implement grouping by account, customer, card, device and payee exactly as each row states. Composite beneficiary history lookup must match customer and payee. Historical absent/null keys cannot match; missing current keys return missing/null rather than zero.
4. Implement all count, sum, max, distinct, latest-value and minutes-since measures. A sum skips absent amounts as the source says. Distinct values retain JSON types. Empty values follow the registry. Latest-value selects the latest eligible event first and does not fall back past a null/missing field.
5. Implement inclusive `[ts-W, ts]` windows and the six current-inclusive features. All other features exclude current. Do not append current before excluded-current calculations. Compute elapsed minutes by integer floor; compute first-seen days using Dhaka calendar dates. Use `ts`, never `received_at`.
6. Preserve all valid processed history regardless of decision, including insufficient-funds and frozen-account declines. Exclude invalid, duplicate, abandoned and still-buffered events. A later ruleset must be able to read history accumulated before that feature was first referenced. Select sufficient retention/indexes accordingly.
7. Implement AST dependency collection for every enabled rule, traversing all nested groups. Return the union of referenced known built-ins/features, including dependencies in nonmatching rules and rules after an earlier stop. Exclude event-field keys and disabled-only dependencies from response `facts`. Resolve missing values to JSON null in output. Unknown concepts/windows are missing; do not invent a feature or make the entire ruleset fail.
8. Implement direct current-event field resolution only under the recorded catalog policy. Preserve the extra-field ambiguity in `spec/ASSUMPTIONS.md`; never erase it by claiming an undocumented choice is official.
9. Create the actual tests named below and the supporting minimal valid event/state builders. Use hand-derived expected values from the sources and scenario matrix. Add a brief implementation note mapping the external registry fields to the internal calculation strategy and document any optimization that retains full semantics.

## Required tests and acceptance commands

Create `tests/test_feature_registry.py`, `tests/test_feature_boundaries.py`, and `tests/test_facts_contract.py` before running these commands. If a test/module is missing, implement it; do not delete its command or describe it as passed.

```bash
python -m pytest -q tests/test_feature_registry.py tests/test_feature_boundaries.py tests/test_facts_contract.py
```

The suite must meaningfully demonstrate:

- Catalog coverage has 49 unique features, eight built-ins and precisely six current-inclusive features, with no unregistered aliases silently accepted.
- Each feature has at least one hand-reasoned positive case and its important empty/missing distinction. Cover every grouping kind and filter, including failed/successful logins and amount thresholds.
- Exact window lower boundary counts; one second outside does not. Current-inclusive vs exclusive semantics differ on otherwise identical events.
- Latest event with null/absent memo yields null even if an earlier memo exists.
- Minutes-since floors 119 seconds to one; Dhaka calendar-day logic differs from elapsed 24-hour logic.
- Large integer amounts, percentages and sums retain exact values. Average monthly outgoing zero uses denominator one.
- New rule dependencies read pre-update history, and declined-but-valid historical events count while duplicates/invalid/lost events do not.
- Facts output includes enabled dependencies after a stop, omits event fields/disabled dependencies, and renders absent facts as null.
- Undefined risk score or unlisted window resolves to missing without invented computation.

Do not add a superficial test that merely iterates the same registry and reuses the production computation as its expected-value function. Small independent hand-built histories and metamorphic properties such as adding an out-of-window event leaving the result unchanged are valuable.

If the project already provides a meaningful lint/type-check command, run it only for a concrete changed-code risk or a required gate. Do not spend the remaining contest window on unrelated refactors or optional repeated test runs.

## Failure handling

Resolve discrepancies against the source PDF first. An unknown concept is expected data and must not be treated as an exception. If a source contradiction requires a choice, isolate it behind the existing assumption policy and label the affected test; do not block all implementation waiting for an organizer response. If an actual test fails, fix the implementation or explain a verified source-based expected-value correction with evidence; never regenerate expected outputs from the implementation.

Do not add Redis, a frontend, or a second feature engine. Do not introduce per-event LLM calls. If existing code has prematurely pruned history based on currently enabled rules, repair that semantic risk now.

## Evidence, commit and continuation

Record the command, actual result, test counts, covered registry counts and relevant failures in the shared evidence ledger. Identify assumption-dependent cases separately. Distinguish feature-unit-test evidence from application/deployment evidence; neither Supabase nor Render is proven by this prompt.

Before the deadline, commit the coherent completed feature layer and tests with a concise message and record the tested commit. Continue directly to prompt 04. If blocked by a real missing capability, record a concrete handoff with completed work, exact failure, remaining risk and the next executable action; do not claim completion.
