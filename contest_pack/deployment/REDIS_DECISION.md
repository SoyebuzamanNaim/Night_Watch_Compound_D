# Redis decision: keep it disabled unless measurements justify it

Decision date: **2026-12-10**.

The user approved Redis only if it actually improves speed. For the selected **one Render Free instance / one Uvicorn worker** architecture, start with **`ENABLE_REDIS=false`** and an empty `REDIS_URL`.

This is an architecture decision, not a claim that Redis is universally slow. An in-process lookup needs no network call, while a separate cache adds another service to deploy and a network request to await. Whether that request saves time depends on the work it replaces.

## 1. Cache hierarchy without Redis

| Layer | Contents | Authority |
| --- | --- | --- |
| L1: bounded in-process cache | Validated compiled ASTs; optional immutable response copies after commit | Disposable acceleration only |
| L2: Postgres compiled-rule cache | Validated AST, exact-content hash, compiler/schema/keyword version and provenance | Durable record of accepted compilation |
| Postgres session/event/ledger tables | Ordered event history, account state, holds/freezes, sequence progress and exact HTTP responses | Authoritative application state |

For a compiler cache key, hash the exact ruleset content with an unambiguous versioned encoding. Include the compiler/schema/keyword-table version and relevant provider/model configuration. Preserve string values, letter case, numeric types, Unicode and ordered arrays. Never use fuzzy text similarity to reuse rules. Compare the stored key/content if needed to protect against a coding error or collision handling mistake.

A cache hit must not rerun an LLM. Concurrent requests for the same cache key should share one in-flight compilation. Rejected provider output is not promoted into the successful cache. Once a compilation is accepted, subsequent uses of that exact cache key reuse the accepted AST rather than alternating provider interpretations.

The dispatcher, evaluator, and ledger must still work correctly after all process caches disappear. Database reads needed for recovery are expected; steady-state work should avoid rereading complete session history for every predicate.

## 2. What Redis may never become

Do not put the only copy of any of these in Redis:

- A balance, reserved amount, hold, freeze, or analyst-verdict effect.
- The processed sequence cursor or permanent gap-skip decision.
- An accepted event or its authoritative cached HTTP status/body.
- The active ruleset version for a session.

Do not introduce Redis distributed locks for this single-worker design. Local dispatch scheduling and atomic Postgres transactions already define ownership. A second lock system increases failure cases and does not make an incomplete ledger atomic.

Render Free Key Value is memory-only and can lose all data on restart. Even its paid persistence modes have stated recovery limitations. Therefore it cannot replace the ledger transaction or response record. [R8]

## 3. A concrete decision test, only if a bottleneck remains

First measure the deployed baseline under the actual workload shape: repeated rule sets, independent sessions, duplicates, a roughly 30-request rush wave, and a rules update. Record p50, p95, maximum elapsed time, query count, database pool wait, compiler calls, cache hit ratio, failures, and process memory.

If the main delay is model compilation, provider rate limits, gap waiting, an inefficient feature scan, or database work required to commit the ledger, a separate rule cache does not remove that cause. Fix the measured bottleneck first.

Only consider Redis if the measurements identify repeated expensive cacheable work that L1 plus Postgres cannot handle within the target. Use the same dataset, concurrency, service region and candidate code for the comparison. Warm both candidates consistently, include cold-cache/restart behaviour, and repeat enough to distinguish an improvement from run-to-run variance. Preserve the measurements and exact code/config versions.

Adopt it only if all of the following hold:

1. The measured end-to-end improvement is material and repeatable, especially for the slowest burst responses.
2. No response, ledger, rule result, or recovery behaviour changes.
3. Redis outage, cache eviction, stale/corrupt entry, and full cache loss safely fall back without losing accepted events or exceeding the request deadline.
4. It fits the remaining contest time and already authorized free resources.
5. The service can start and run with Redis unavailable; cache timeouts are bounded by the same request deadline.

If those conditions are not demonstrated, keep the default disabled and state that adding it was unnecessary or unproven. Do not spend the deadline building an optional cache benchmark when the correctness gates are still open.

## 4. If Redis is justified before the cutoff

Prefer a same-region cache with the app. Render documents that region alignment enables its private network and reduces distance between services. Its Free Key Value offering has limited memory/connections and no persistence; verify the account's current availability before provisioning. [R8, R9]

Upstash is an alternative only after a measured comparison. Its REST interface uses HTTP requests, so placing it in a different region or looking up every decision over HTTP adds a network dependency compared with the existing L1 cache. That is a design tradeoff, not a measured latency number. Do not use a temporary unclaimed database whose expiry is shorter than the contest's required online period. [C1]

If adopted, set explicit cache key versions, bounds/TTL, error handling and a short timeout. Store only reconstructible compiled-rule entries or other proven-safe cached data. Do not let a successful Redis write substitute for the Postgres commit. Re-run the relevant hosted and recovery checks, record the result, then freeze the final implementation.

No Redis or Upstash service is provisioned by this document. No paid cache is authorized. Source URLs and checked dates are in `spec/INFRA_SOURCES.md`.
