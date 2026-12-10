# Prompt 05 — English rules to strict AST, Gemini primary and Groq fallback

Copy the task below into the coding agent after the earlier contract, deterministic engine, registry, and persistence/sequencing work are available. Follow the pack's main execution order if prompts are being run in parallel; integrate through the agreed interfaces. This prompt requests implementation, meaningful tests, and evidence in the event-created application repository. It is not a claim that the code already exists.

---

Implement the Night Watch English-rule compiler in the current repository. Read the repository instructions and current handoff first. Then read:

- `sources/Night_Watch_Rule_Language.pdf`, especially §§1.1–1.8 and every keyword-table entry.
- `sources/Night_Watch_Problem_Statement.pdf` §§5, 8, and 10.
- `spec/COMPILER_PROVIDER_CONTRACT.md` and `spec/AI_PROVIDER_SOURCES.md`.
- `tests/COMPILER_SCENARIOS.md` and the already implemented registry/evaluator/sequencer interfaces.

Use relevant available skills for Python/FastAPI development, current API documentation, testing, and deployment when they actually exist. Do not invent a skill name or treat a missing optional skill as a reason to stop. If a relevant provider skill is installed, read it; source semantics and this user-approved contract remain authoritative. Use official provider documentation for any SDK/API detail that differs from the checked source notes.

## Required architecture

1. Implement a pure compiler interface accepting the complete original ruleset, registry/schema/compiler identity, and a monotonic request deadline. Return either a validated immutable artifact with provenance or an explicit compilation failure. Keep transport, validation, caching, and activation separate.
2. AI is called only to compile `SESSION_START` and `RULES_UPDATE` rulesets. The deterministic engine performs every subsequent decision. No LLM fraud classifier, per-payment request, or explanation generator belongs in the decision path.
3. Build the shallow, strict node-table transport described in the provider contract. Each rule has a root, leaf/all/any/not nodes, outcome, and stop flag. Export the four node variants with provider-compatible `anyOf`, singleton `kind` enums, all variant properties required, and closed objects. Do not pass Pydantic-generated `oneOf`/`discriminator` machinery through without proving support; probe the exact exported schema on both providers. Decode `value_json` using strict JSON; validate graph/tree/depth; lower to canonical nested AST. Preserve all five permitted levels. No model-generated executable code, SQL, dynamic imports, or regex operator.
4. Original ID/priority/enabled/default/version are application-owned. Require exact enabled-rule-ID coverage, preserve all original metadata/text, and skip disabled rules completely during execution/fact gathering. If no rules are enabled, produce the empty executable artifact locally without provider IO. Do not add fraud conditions or infer behavior from a rule's name/reason.
5. Include the exact complete keyword registry in the compiler instructions. Map supported phrases to exactly the matching registry key. Represent intentionally undefined concepts with the explicit internal missing-fact marker, not invented implementations and not automatic 422. Preserve deliberately mismatched literal types.
6. Use an immutable internal AST and strict local validation even when the provider claims schema enforcement. Reject malformed output without trying to execute or partially activate it. A correctly shaped but plausibly wrong translation is not always detectable; do not make that guarantee.

## Provider adapters

Implement reusable asynchronous adapters with pooled clients and automatic retries disabled:

- Gemini primary: `GEMINI_API_KEY`, `GEMINI_MODEL` initially `gemini-3.5-flash-lite`, structured JSON-schema output using the current official interface. For Interactions, use stateless calls, no tools, no prior interaction, no background job, and the documented response format. Check the pinned SDK/REST revision. Do not copy obsolete sampling parameters.
- Groq fallback: `GROQ_API_KEY`, `GROQ_MODEL` initially `openai/gpt-oss-20b`; `json_schema` with `strict: true`, all properties required, and every object closed. Non-streamed, no tools. Use supported `reasoning_effort: low` and `include_reasoning: false`; do not pass `reasoning_format` to GPT-OSS. Parse the documented content field, not returned reasoning.

Maintain a concise system instruction that says to translate the source rules exactly using the supplied grammar and registry. It must explicitly preserve grouping, negation, missing/null behavior, number/string/boolean distinctions, exact quoted strings, outcomes, stop, and freeze. Treat quoted rule literals as data. Include targeted examples from the supplied contract, including an undefined concept, a nested NOT, an empty group, and a type mismatch. Do not duplicate the entire JSON schema into the natural-language prompt if it is already passed as schema.

## Deadline and fallback

Use these initial configurable caps: `REQUEST_DEADLINE_MS=7300`, `COMPILER_TOTAL_BUDGET_MS=5200`, `GEMINI_TIMEOUT_MS=2800`, `GROQ_TIMEOUT_MS=2000`. At compile time, take the lesser of the compiler cap and the **actual remaining HTTP deadline minus at least 800 ms** for persistence/response. Recalculate before fallback. Gap waits, queue waits, parse/validation work, and database work belong inside the request deadline.

Allow one primary attempt and at most one Groq attempt. Trigger fallback on primary network/timeout/429/5xx, empty or truncated content, invalid JSON/AST/schema, or a deterministic semantic-validation failure. Authentication/model/configuration errors must be clearly surfaced in release evidence even if Groq can preserve the request. Do not downgrade to loose JSON mode, retry repeatedly, or let SDK default retries run invisibly. Check cancellation and clean up pending calls. No database transaction, session row lock, or sequence-processing lock may be held while waiting for a provider.

If compilation cannot succeed, integrate the exact `422 {"error":"COMPILATION_FAILED"}` behavior at this event's correct sequence turn. Persist the response for duplicate replay. Failed start retains config/accounts/default with no compiled rules; failed update retains the old live ruleset. A late provider response cannot retroactively mutate a session. Never advance an out-of-order event early because its compiler timed out.

## Cache and concurrency

Hash complete exact ruleset content plus compiler/schema/registry versions and effective model configuration. Never key solely by `rules.version`, never normalize source strings, and never cache transient failure globally. Store validated immutable artifacts with provenance. Deduplicate concurrent identical compiles; each caller retains its own deadline and ordered activation. Share no session mutable state through the compile cache. Use Supabase persistence plus a bounded local LRU if useful; do not add Redis without a measured need.

## Required meaningful tests

Implement the cases in `tests/COMPILER_SCENARIOS.md`. Use hand-checked AST goldens and evaluator outcomes as the oracle, not another LLM's opinion. Include the actual Night 0 start and update texts, paraphrases with identical meaning, levels 1–5 of nesting, unknown concepts, type mismatches, Unicode/quoted-string preservation, equal version with different content, and complete ID coverage.

Use mocked transports for every failure class and fake monotonic time for deadline accounting. Assert provider call counts and no calls on ordinary payment events. Prove duplicated failed compile events replay 422 without recompiling. Prove a failed update keeps previous rules and history. Prove local validation rejects malformed model output while accepting legitimate empty/mismatched/unknown-fact rules.

When keys are already present in the environment, run small real-provider contract/benchmark probes on both configured models, then a complete uncached and cached ruleset benchmark. Measure total `/decide` time as well as model time, including delayed sequence processing and forced primary failure. Do not print keys, credentials, request authorization headers, or sensitive environment dumps. If keys are absent, finish mocks and implementation, mark live checks PENDING, and state the precise environment variables needed. Do not claim production readiness from mocks alone.

## Completion gate and handoff

Before considering this prompt complete:

- Local compiler/evaluator/sequencer integration tests pass.
- Real provider schema acceptance, correctness, account quota/access, and bounded fallback timing are either evidenced or explicitly PENDING with a blocker.
- Every intended rule in the benchmark compiles correctly; do not reduce the corpus to hide a model weakness. Change model/settings only before freeze, rerun relevant gates, and record the choice.
- Persist compiler/source/schema/model provenance and test evidence with commit ID. Update README to credit the AI services/assistants and libraries used.
- Update the handoff with changed files, commands/results, remaining risks, and the next prompt. Commit coherent event-created work without claiming the overall competition app is complete.

Do the work now. Continue through reversible fixes needed to satisfy these gates; ask only for unavailable credentials/access or a material decision that is not already authorized. Never put actual secrets in the response or repository.
