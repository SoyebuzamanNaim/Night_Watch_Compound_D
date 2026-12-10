# Prompt 09 — Prove bounded Gemini-to-Groq fallback and latency

## Inputs

Read `spec/COMPILER_PROVIDER_CONTRACT.md`, `tests/COMPILER_SCENARIOS.md`, and `deployment/REDIS_DECISION.md`. Work against the integrated service.

## Work

1. Verify the configured model IDs, account access, and API request/response shapes with small, non-sensitive rule compilations. Record the provider, model, SDK/API version, outcomes, and timings without exposing keys. If no live calls were performed, mark the check `NOT_RUN`, not `PASS`. A paid tier or budget upgrade is not automatically authorized.
2. Benchmark cold and warm caches; one and several concurrent session starts; rule changes expressed through varied paraphrases; deep nesting; quoted Bangla; unknown concepts; and reuse of identical rules across sessions. Use the complete keyword registry and a validated AST. If a candidate model cannot meet correctness or latency requirements, fix its integration contract or choose another supported model within the access already authorized. Record the reason for the change. Never conceal a failure by approving events by default.
3. Inject Gemini timeouts, connection failures, HTTP 429 and 5xx responses, malformed JSON, invalid schemas, and detectable semantic inconsistencies. Each case should attempt Groq only when enough total budget remains. A successful primary call must not call Groq. Groq failures must produce the exact specified 422 state behavior within the budget. Invalid authentication or configuration must be reported clearly and may use the bounded fallback; do not repeat permission failures in a retry loop.
4. Disable or override automatic SDK retries so that the two providers cannot each consume a separate eight seconds. The proposed caps are `REQUEST_DEADLINE_MS=7300`, `COMPILER_TOTAL_BUDGET_MS=5200`, `GEMINI_TIMEOUT_MS=2800`, and `GROQ_TIMEOUT_MS=2000`. Each cap is also bounded by the actual time remaining from request ingress, minus a commit/transport reserve of at least 800 ms. These are initial engineering caps, not performance guarantees. Test queue/gap waiting and provider fallback together.
5. Verify each provider individually with live calls. Then use isolated mocked or fault-injected tests to verify automatic failover. Distinguish those evidence categories. Do not damage production credentials or leave fault-injection routes publicly accessible.
6. Profile bursts of 30 requests and multiple sessions using realistic state, history, and rule updates. Capture p50, p95, maximum latency, every timeout, and the durations of DB pool waits, queue/gap waits, compilation, engine execution, and commits. Every tested `/decide` request must finish in less than eight seconds as measured externally; report the maximum and slowest requests as well as the average. Include the actual resource constraints of Render Free.
7. Optimize demonstrated bottlenecks through compilation/content caching, short transactions, bounded DB round trips, history indexes, and batched lookups. Avoid a remote query for each feature or rule. Keep Redis disabled unless an A/B test with identical inputs and configuration shows repeatable improvement in total request latency and correct behavior during outages or eviction. A faster isolated cache benchmark is insufficient. A paid Redis resource requires new approval.

## Deliverables

Implement `scripts/provider_smoke.py` and `scripts/load_check.py`, or documented equivalents. Add meaningful tests in `tests/test_provider_failover.py`. Produce `evidence/provider-benchmark.json`, `evidence/load-local.json`, and the final Redis decision. Keep observed provider quotas separate from synthetic failure tests. If keys or access remain unavailable, document the missing live checks and continue all independent packaging work.

## Next

Continue to Prompt 10 for verification of the hosted service and its monitor.

## Evidence, failure handling and continuation

Run the concrete commands from `APP_ROOT` after creating the named deliverables. Substitute only documented paths and never fabricate output. Record the actual command, result, environment, commit, and evidence paths in `evidence/test-ledger.jsonl` and `docs/handoff.md`. Fix failed tests and rerun the directly affected cases. Do not rewrite official expected answers to match a bug. A missing external credential blocks only the dependent live check; finish all independent local work first. Commit only before the official deadline, then continue to the next main prompt without another routine confirmation. Follow `AGENTS.md` and its freeze rule.
