# Requirements traceability

Authority: original source PDFs under PACK_ROOT/sources; source hashes verified in evidence/source-verification.json. Detailed catalog and complete conformance mapping: ../prompt/spec/FEATURE_REGISTRY.json and ../prompt/spec/CONFORMANCE_MATRIX.md. Copies of source bytes remain untouched.

PS §§5-8: /health, /decide, 8-second end-to-end timeout, 15 event types, exact validation and replay errors -> validation/main/dispatcher tests.
PS §10: incoming/frozen/funds/rules/capacity/freeze/apply pipeline, holds and verdicts -> ledger/verdict/capacity tests.
RL §§1.1-1.8: all 10 operators, max 5 condition levels, compile only on starts/updates, missing concepts, 422 transitions -> rules/compiler tests.
RL §2: 49 features, 8 builtins, 36 explicit event paths -> feature registry/boundary/facts tests.
PS §11 nine dimensions: facts 18, rules 14, concurrency 12, ordering 12, consequences 12, ledger 10, idempotency 9, validation 7, isolation 6. Cover these in conformance-matrix documentation; hidden tests unavailable.
PS §4 and Rulebook §§3.1/4.1: event-created repository, regular commits, no late changes, uptime through longer 14 December interval -> release evidence and handoff.
Assumptions A1-A5 are provisional and copied to docs/assumptions.md. They are not organizer confirmation.
