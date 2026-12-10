# Proposed implementation architecture

## Runtime shape

A single FastAPI web service on Render Free with one async Uvicorn worker. Multiple sessions advance concurrently; each session has one sequenced dispatcher. PostgreSQL is the durable authority. Process memory accelerates lookups but is rebuildable. No Redis is required for correctness.

## Proposed module boundaries (freeze in prompt00)

- app/main.py: app lifespan, health, POST/decide, exact error mapping and response serialization.
- app/models.py and app/validation.py: typed internal data, strict validation and canonical identity.
- app/db.py: pool lifecycle, short atomic transactions, migrations/version checks, repositories.
- app/dispatcher.py: per-session pending requests/futures, duplicate attachment, gaps, deadlines and recovery.
- app/features.py: registry-driven feature and built-in calculation from complete valid processed history.
- app/rules.py: compiled AST interpreter, dependency collection, sorted rule evaluation, provisional combine policy.
- app/ledger.py: ordered state transition, financial pipeline, holds/verdicts/capacity/freeze.
- app/compiler/: provider adapters, AST normalization/validation, content cache and bounded Gemini/Groq failover.

Suggested pure interfaces: validate_event(raw,context) -> ValidatedEvent or APIError; compute_facts(event,state,dependencies) -> facts; evaluate_rules(compiled,event,facts) -> RuleOutcome; apply_event(state,event,compiled) -> Transition(state_delta,response,history_delta); compile_ruleset(raw,deadline) -> CompiledRuleset or CompilationFailure. Side effects belong in dispatcher/repository/provider adapters, not the pure evaluator. Final exact types belong in APP_ROOT/docs/interfaces.md before parallel work.

## Durable storage and atomicity

Use composite session keys throughout. Tables may be normalized or snapshot+journal, but must support sessions/config/nextseq/skipped ranges, accounts, valid accepted event payloads and status/response, holds/verdict resolution, hourly capacity, and compiled content cache. Unique(session_id,seq) for accepted deliveries. A 400 must never be persisted as an accepted event. Persist pending records if recovery requires them; do not pretend uncommitted in-memory buffers are durable.

Apply the financial transition, update session progress/history, and store exact HTTP status/body in one transaction. Commit before resolving request futures. An uncertain commit is resolved by rereading persisted identity/status; never blindly repeat a debit. Roll back in-memory speculative state on failure or reconstruct from the last committed state. Use a short session row lock or version compare-and-swap to guard ownership during commit. One local dispatcher alone is not a database invariant.

## Waiting and concurrency

The HTTP handler validates before accepted enqueue, sets an ingress monotonic deadline, then attaches to a session future. Hold the enqueue lock only briefly. Gap waiting and remote compilation do not occupy a DB connection or prevent an earlier event from entering. Cancellation/disconnect must not cause a committed response to be lost; retries replay it. No endpoint responds with an early ACK/job-id before the required event outcome is known.

## Compiling

Compile complete rulesets using bounded provider calls, cache validated output by full content plus compiler/schema/registry/model configuration identity. Do not key only by ruleset version or carry customer/history/balance across sessions. Compilation may be prepared while a rules event waits if implemented safely, but activation is only at its sequence position. Complete dependency extraction includes all enabled rules, even after stop.

## Persistence/precision

Use Python integer arithmetic and compatible exact database representation. The spec permits values above32bits; never silently round through float or a JavaScript-number serializer. Store preserved payloads and response JSON with a type-aware codec. Retain raw/indexed history or sufficient state for every predefined feature, including latest/since features without a finite window. Do not prune all old events merely because the longest finite rolling window is120minutes.

## Deployment and observability

Build from pinned requirements.txt and a pinned supported Python version. Apply schema migrations explicitly before deployment; startup checks schema and reconstructs service state without resetting the database. Expose /health only as specified; request logs record timings and provider outcome categories without keys/DSNs. Observe DB wait, queue/gap wait, compiler time, commit time and full request time. The public /decide contract stays synchronous and unchanged.
