# Rule compilation

Only SESSION_START and RULES_UPDATE call the compiler. Financial decisions and explanations use deterministic code. Compiler inputs contain rules and the keyword catalog, never session balances/history or transaction memo data outside quoted rule literals.

Gemini primary uses `gemini-3.5-flash-lite`, POST v1beta/interactions, `Api-Revision: 2026-05-20`, stateless `store:false`, structured JSON schema, no tools and no sampling overrides. Groq fallback uses `openai/gpt-oss-20b`, openai/v1/chat/completions, strict json_schema, low reasoning effort and include_reasoning:false. Both adapters use pooled HTTPX with retries=0. Ordinary payments never invoke a provider.

The transport schema has four closed node variants (leaf/all/any/not) under anyOf. Every property is required. Local validation checks exact enabled-ID coverage, original metadata, node types/IDs/references, cycles, shared/unreachable nodes and root depth1 through5. Strict JSON decoding rejects duplicate object keys and NaN/Infinity; value_json preserves arbitrary-size integers, exact Unicode and all literal types. Explicit undefined source concepts use __MISSING__; a generated unregistered keyword fails validation. Detectable source outcome/freeze/stop and literal contradictions fail validation. Shape validation cannot prove arbitrary English meaning; real goldens remain necessary.

The complete semantic catalog retains all49features,8builtins and36event paths. Repeated feature columns/source provenance prose are factored out of the wire prompt; original full registry remains app/data/feature_registry.json and is hashed. This reduced instructions from47606 to14748characters. Tests verify every semantic row/column and event path survives. Registry/schema/full-effective-instruction hashes and model/API settings enter the complete exact-content cache identity; version labels alone never identify content.

Successful immutable artifacts use a128-entry process LRU and PostgreSQL compiled_cache; callers receive detached copies. Identical concurrent compilations share one task. Each caller retains its ingress deadline; an expired/disconnected waiter does not cancel eligible other waiters. Last-waiter cancellation cancels abandoned work. Corrupt L1/durable artifacts are rejected before use. Transient failures are not globally negative-cached. Each consumed event's422 remains authoritative in the event journal independently of compile caching.

One shared compiler deadline is min(start+5200ms, actual ingress deadline minus800ms commit reserve). Primary has at most2800ms and fallback at most2000ms, each recomputed from remaining budget, with one attempt per provider. The initial caps are measured engineering settings, not availability promises. Compilation errors become CompilationFailure; the dispatcher persists the specified422 transition at the event's sequence turn. Missing credentials never select a fake compiler.

## Observed evidence

`python -m pytest -q tests/test_compiler_validation.py tests/test_provider_failover.py`:105passed. Tests cover structural/literal/metadata validation, all five depths, Night0 AST goldens, every primary fault class, bounded fallback, deadline after a2200ms artificial gap, cache identity/recovery/corruption, cancellation and singleflight. Provider responses in these tests are mocked. Scoped Ruff passes.

Real Gemini key supplied securely during the event. The first full-prose-registry probe timed out at2803.6ms; retained in evidence/provider-gemini-live.json. After semantic prompt compaction the exact large-integer golden passed at1556.699ms (evidence/provider-gemini-live-compact.json). A later direct run passed the same golden at2323.899ms, Night0 start at1858.593ms, and Night0 update at1809.086ms (evidence/provider-gemini-night0-live.json). Those successful artifacts contain only synthetic source rules/ASTs under evidence/provider-gemini-artifacts/. They prove these tested provider/schema/golden cases, not all future translations or hosted latency.

An additional real five-rule corpus returned local InvalidArtifact at2270.022ms; evidence/provider-gemini-extended-live.json retains the failure. It is being investigated, and is not a passed gate. Groq live calls remain NOT_RUN because its key has not been supplied. Automatic fallback is proven by fault-injected local tests, not by a live Groq response. Hosted Render/Supabase timing is outside this module's evidence.

## Repeatable probes

Use a secure environment or ignored key file, never inline keys:

    python -m scripts.provider_smoke --provider gemini --env-file .env.secrets --fixture contest_pack/sources/Night_Watch_Night_0.json --report evidence/provider-gemini-repeat.json
    python -m scripts.provider_smoke --provider groq --env-file .env.secrets --fixture contest_pack/sources/Night_Watch_Night_0.json --report evidence/provider-groq-live.json

`--extended` adds the independently authored nesting/Unicode/undefined-window/type/empty-group corpus. Direct probes intentionally bypass caches and automatic fallback. Results identify provider, model, API revision, source/schema/compiler hashes, exact counts, elapsed time and status. Missing keys are NOT_RUN. Failure diagnostics expose only safe categories/statuses, never response bodies, URLs containing keys or exception strings from HTTP/database providers. Models and code/config must remain unchanged after the contest freeze.

Current official references checked during implementation: [Gemini structured output](https://aistudio.google.com/docs/structured-output), [Interactions API resource](https://aistudio.google.com/api-reference/interactions-api), [Gemini candidate](https://aistudio.google.com/docs/models/gemini-3.5-flash-lite), [Groq structured output](https://console.groq.com/docs/structured-outputs), [Groq reasoning options](https://console.groq.com/docs/reasoning).
