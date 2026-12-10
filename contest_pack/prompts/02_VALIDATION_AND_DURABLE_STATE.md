# Prompt 02 — Implement exact validation and durable identity

## Inputs

Read `spec/API_CONTRACT.md`, `spec/ASSUMPTIONS.md`, §§7–8 of the original Problem Statement, the agreed interfaces and the bootstrap repository.

## Implement

1. Parse JSON while preserving exact whole numbers. Return HTTP 400 with `MALFORMED_JSON` for invalid JSON or a non-object body. Do not let FastAPI/Pydantic's default validation leak an incorrect 422 response.
2. Validate the required envelope and all 15 event shapes using strict JSON types, exact enums, valid calendar timestamps with the `+06:00` offset and whole seconds, and positive integer amounts. Explicitly permit optional/nullable `memo` and required-but-nullable `counterparty.first_seen`. Preserve open text, case and spacing, and ignore harmless extra fields for business behavior under the documented policy.
3. Validate session/account references against the appropriate state without accepting invalid events. `SESSION_START` creates a session through its ordered transition; it must not be rejected by the generic `UNKNOWN_SESSION` path. A start whose compilation fails still establishes config/accounts/default as specified. A money event's source account and an INTERNAL transfer's receiver must exist.
4. Define a canonical, type-preserving payload identity. Ignore object-key order while retaining list order and values, and document the A3 treatment of extra keys. Test boolean versus number, null versus missing, and genuinely different payloads.
5. Create the actual schema for session config/progress, accounts, accepted events with a unique `(session_id, seq)` key, exact response bodies/statuses, holds, hourly capacity, skipped ranges and compiled-rule cache, or an equivalent transactionally sound representation. Every foreign key, query and update must retain session scope where required for isolation.
6. Implement transaction methods that atomically commit a transition and its exact response. A 400 must not mutate event rows, sequence progress, history or caches. A 409 must not overwrite the original accepted row. Provide a defined path for cached 422 compilation failures.
7. Verify that recovery reads and JSON/number storage preserve exact values beyond 32 bits. Avoid floating-point conversion. If using a 64-bit database column, prove that every permitted input fits or choose exact numeric storage without inventing a specification limit.

## Required tests

Create `tests/test_validation.py` and `tests/test_persistence.py`. Cover every specified error code/type, nullable exceptions, unknown extra fields, non-object JSON, invalid dates/enums/amounts, duplicate identity and a failed transaction. Test persistence against a real disposable Postgres-compatible database, not only mocks. Prove that an invalid event at sequence `k` can be followed by a valid event at that same sequence.

```bash
python -m pytest -q tests/test_validation.py tests/test_persistence.py
```

A model-provider error does not belong in generic input validation. Incoming rulesets are guaranteed to be well formed. An undefined concept has missing-fact semantics; it must not produce a 400 or an automatic whole-ruleset 422.

## Next

Proceed to prompts 03, 04 and 05 according to the agreed independent module ownership. Integrate their contracts before prompt 06.

## Evidence, failure handling and continuation

Run the concrete commands from `APP_ROOT` after creating the named deliverables. Substitute only documented paths, and never fabricate command output. Record the command, actual result, environment, commit and evidence paths in `evidence/test-ledger.jsonl` and `docs/handoff.md`. Fix failing tests and rerun directly affected cases. Do not rewrite official expected answers to match a bug.

A missing external credential blocks only the dependent live check; complete independent local work first. Commit only before the official deadline, then continue to the next main prompt without another routine confirmation. Follow `AGENTS.md` and its submission-freeze rule.
