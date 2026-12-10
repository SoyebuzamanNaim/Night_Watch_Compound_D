# Official AI provider source notes

Checked: **2026-12-10**. These notes describe the public documentation observed that day. The real account's access, quotas, SDK compatibility, exact-schema acceptance, latency, and translation quality are not yet tested. Recheck availability before the competition deployment freeze; never silently update the frozen deployment afterward.

## Recommended initial pair

Use `gemini-3.5-flash-lite` as the Gemini primary candidate and `openai/gpt-oss-20b` on Groq as the fallback candidate. Both names appear in official provider documentation. Select the final pair only after the compiler correctness/deadline gate. No numerical latency promise is made.

## Google / Gemini

1. [Gemini 3.5 Flash-Lite model page](https://aistudio.google.com/docs/models/gemini-3.5-flash-lite). Confirms model ID and structured-output support. Google describes it as designed for lower latency and high-throughput execution; that is a provider description, not our benchmark.
2. [Model catalog](https://aistudio.google.com/docs/models). Lists 3.5 Flash-Lite as stable. It states that 2.5 Flash is deprecated and routes to 3.5 Flash-Lite; 2.5 Flash-Lite access is restricted to prior 2.5 users. Therefore do not copy an old 2.5 default into a new account's deployment.
3. [Deprecations](https://aistudio.google.com/docs/deprecations). Records the December 1, 2026 2.5 Flash change. Pin an actual available model ID and record what was exercised.
4. [Structured outputs](https://aistudio.google.com/docs/structured-output). Current examples use `client.interactions.create` and `response_format` with `type: "text"`, `mime_type: "application/json"`, and `schema`. The REST example uses `POST https://generativelanguage.googleapis.com/v1beta/interactions` and API revision `2026-05-20`. The API supports a JSON Schema subset; complex schemas can be rejected and some constraints are not enforced. Validate locally.
5. [Interactions API overview](https://aistudio.google.com/docs/interactions-overview). The current interface is generally available and recommended for new work; the older `generateContent` interface remains supported. Use `store: false` for stateless compiler calls and omit previous interaction IDs. Do not mix the two interfaces' request shapes.
6. [Gemini 3.6 / 3.5 migration guidance](https://aistudio.google.com/docs/whats-new-gemini-3.6). Documents the 3.5 Flash-Lite minimal thinking default, removal/deprecation of old sampling parameters, and model-turn prefill restrictions. Start with supported defaults; do not assume `temperature=0`, `top_p`, `top_k`, or an old thinking-budget field remains appropriate.
7. [Rate limits](https://aistudio.google.com/docs/rate-limits). Limits depend on model and project/account tier, and apply across project keys. Check the user's actual active RPM/TPM/RPD limits in AI Studio. No single generic free-tier RPM number is safe to promise for the chosen account. Separate batch quotas from synchronous request quotas.

The older official URLs under `https://ai.google.dev/gemini-api/docs/` redirected to these Google AI Studio documentation pages during this review. Do not use third-party mirrors to select API shapes or model IDs.

## Groq

1. [Structured Outputs](https://console.groq.com/docs/structured-outputs). Lists `openai/gpt-oss-20b` and `openai/gpt-oss-120b` as supporting `strict: true`. The request uses `response_format.type: "json_schema"`. Every property must be required and all objects must specify `additionalProperties: false`; union members must obey the same subset. JSON Object mode promises JSON syntax rather than matching the application schema. Streaming and tool use are not supported with this structured-output mode.
2. [Supported models](https://console.groq.com/docs/models). Lists both GPT-OSS sizes as production models. Token-throughput figures are provider benchmarks and do not establish this application's end-to-end latency. The smaller 20B model is the initial fallback candidate; 120B is an alternative only if measured accuracy needs it and the deadline still passes.
3. [GPT-OSS 20B model page](https://console.groq.com/docs/model/openai/gpt-oss-20b). Confirms the actual model path and provides model-specific documentation. Pin the exact ID used in successful evidence.
4. [Reasoning options](https://console.groq.com/docs/reasoning). GPT-OSS accepts `reasoning_effort` values `low`, `medium`, and `high`. It supports `include_reasoning: false`; it does not support `reasoning_format`. This pack starts with `low` plus no returned reasoning, then measures correctness and deadline behavior.
5. [Rate limits](https://console.groq.com/docs/rate-limits). Limits apply at organization level; check account-specific limits and returned headers. The visible free-plan summary for GPT-OSS 20B at review time was 30 RPM, 1,000 RPD, 8,000 TPM, and 200,000 TPD, with possible exceptions. Developer-plan limits differ. Do not treat this snapshot as guaranteed account entitlement or ignore token quotas when sending the full registry.

## How the implementation should use these sources

- Create one independent adapter per provider; normalize both to the same internal compiler result or typed provider failure.
- Pin a tested SDK version, or implement documented REST requests with a pinned revision where required. Test actual response-envelope extraction; do not parse reasoning text as compiler JSON.
- Compile a whole ruleset in one bounded request where feasible. Include the complete registry compactly, without omitting semantics merely to save tokens. Measure token use against real quotas.
- Run all five supported condition nesting levels through the actual portable schema. Do not assume provider schema validity from local Pydantic validity.
- Record model/config/schema/registry hashes with successful benchmark evidence. Model output may be schema-valid and semantically wrong; the deterministic oracle is the deciding check.
- A network fault, 429, 5xx, malformed/empty result, or invalid generated AST can trigger the one fallback attempt. SDK retries must not silently spend the 8-second request budget.
- Public documentation review is complete for these choices. **Live API access, billing/quota status, compiler quality, cold/warm latency, and deployed fallback behavior remain PENDING until actually tested.**
