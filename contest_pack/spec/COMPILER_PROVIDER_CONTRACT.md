# Rule compiler and provider contract

Status: implementation contract, not an implemented or benchmarked service. Checked against the supplied competition PDFs and official provider documentation on **2026-12-10**. Live provider tests require keys configured in the deployment environment; no credentials belong in this pack.

## 1. Scope and boundary

Use AI only to translate a complete ruleset received on `SESSION_START` or `RULES_UPDATE` into a validated internal representation. Every later fraud decision, fact calculation, balance change, freeze, reason code, explanation, and ordering decision is deterministic application code. Do not call an LLM for individual payment decisions or decide which events are fraudulent using model judgment.

The authoritative grammar is `sources/Night_Watch_Rule_Language.pdf`, especially §§1.1–1.8 and the complete keyword table in §2. `sources/Night_Watch_Problem_Statement.pdf` §§5, 8, and 10 govern HTTP, response fields, and state transitions. The original documents take priority over this implementation contract.

The compiler receives the entire ruleset, the exact compiler instructions, the complete current keyword registry, and a schema. It receives no account balances, session history, analyst verdict records, or provider conversation from another session. A ruleset version is a label, not a unique content identity.

## 2. Verified initial provider choices

| Setting | Initial value | Release gate |
|---|---|---|
| `COMPILER_PRIMARY_PROVIDER` | `gemini` | A real call succeeds with the configured account. |
| `GEMINI_MODEL` | `gemini-3.5-flash-lite` | Complete benchmark corpus passes; model/parameters/API mode are recorded. |
| `COMPILER_FALLBACK_PROVIDER` | `groq` | Fault injection actually invokes this adapter. |
| `GROQ_MODEL` | `openai/gpt-oss-20b` | Same corpus and fallback deadline tests pass. |
| `GEMINI_API_KEY` | Secret environment value | Never written to repository, pack, screenshots, or logs. |
| `GROQ_API_KEY` | Secret environment value | Same handling. |

These are documented model IDs, not invented future aliases. They are **candidates**, not a claim that either model will satisfy the contest latency or translation accuracy. The source links and current API details are in `spec/AI_PROVIDER_SOURCES.md`. Read them before coding; pin a working SDK version or explicit REST API revision and test the actual schema. Do not switch models automatically after the competition freeze.

Gemini: use the current structured-output interface with an explicit JSON schema. The official current Interactions API accepts `response_format` containing `type: "text"`, `mime_type: "application/json"`, and `schema`. Prefer stateless calls (`store: false`), no tools, no previous interaction ID, and no background execution. The current model defaults to minimal thinking. Do not copy unsupported legacy sampling settings into the request.

Groq: use `/openai/v1/chat/completions` with `response_format.type = "json_schema"`, `json_schema.strict = true`, a schema name, and the schema itself. All properties must be required and every object closed with `additionalProperties: false`. Use a non-streamed call without tools. For this GPT-OSS model, `reasoning_effort: "low"` and `include_reasoning: false` are documented options; `reasoning_format` is not supported. Do not mistake `json_object` mode for strict schema enforcement. Local validation remains mandatory for either provider.

## 3. Application-owned metadata

Copy `version`, `default`, each rule's `id`, `priority`, and `enabled` from the input without modification. The model may echo rule IDs so its results can be joined; it does not control the original metadata. Compile the enabled rules, requiring exactly one compiled result per enabled rule ID, no duplicates, no omissions, and no invented IDs. Preserve disabled rules' original metadata/text without executing them or gathering their facts. A ruleset with no enabled rules can produce a validated empty executable artifact locally without a provider call. Do not silently truncate the enabled ruleset to fit a token limit. The cache identity still includes the complete original ruleset, including disabled rules.

A provider returns the condition, decision, reason, freeze flag, and stop flag for each rule. Decisions are `APPROVE`, `HOLD`, or `DECLINE`. Rule reasons are `ACCOUNT_TAKEOVER`, `MULE_ACTIVITY`, `SOCIAL_ENGINEERING_SCAM`, `CARD_TESTING`, `DORMANT_REACTIVATION`, or `NONE`; system pipeline reasons are not rule outputs. Freeze defaults to false when the text does not say to freeze and is only valid on a decline rule. Stop is always stated in the source text and must be represented explicitly.

## 4. Portable structured transport and canonical AST

Use a **flat node table as provider transport**, then lower it deterministically to the canonical nested AST. This keeps the provider schema shallow while still representing all five permitted levels of condition nesting. It avoids assuming that two providers support identical recursive-schema machinery.

The transport envelope contains `rules`, an array of objects with exactly `id`, `root`, `nodes`, `then`, and `stop`:

- `id` is the original rule ID; `root` is an integer node ID local to that rule.
- `then` has exactly `decision`, `reason`, and `freeze`.
- `nodes` contains four tagged, closed object variants, expressed in the provider JSON Schema with `anyOf`.
- Leaf node: `node_id`, `kind: "leaf"`, `fact`, `op`, `value_json`.
- All node: `node_id`, `kind: "all"`, `children` (ordered integer node IDs).
- Any node: `node_id`, `kind: "any"`, `children` (ordered integer node IDs).
- Not node: `node_id`, `kind: "not"`, `child` (one integer node ID).

For portability, give each variant's `kind` a singleton string enum and mark all of that variant's properties required, with `additionalProperties: false`. Do not assume a raw Pydantic discriminated-union schema is provider-compatible: it may emit `oneOf` or a `discriminator` keyword, while the reviewed Groq documentation explicitly supports `anyOf`. Convert/export the schema deliberately and probe the exact resulting schema against both providers. Local schema validity does not prove that either live API accepts it.

`value_json` is a JSON string containing exactly one serialized JSON value. Decode it with a strict JSON parser, never `eval`. This deliberately preserves literal types and arbitrary-size integers without a very large recursive literal schema. Reject malformed JSON, non-JSON constants such as NaN/Infinity, and provider-created numeric rounding. Preserve JSON strings exactly, including Bangla, case, whitespace, combining characters, escapes, and empty strings. Do not normalize strings during compilation. For `is_missing`, use a valid ignored value such as the JSON text `null`.

Validate node IDs, references, one root, reachability, absence of cycles, and tree structure before lowering. Count **condition nesting**, not JSON wrapper depth; the root condition is level 1. Empty `all` and `any` children are valid. Every node must belong to the rule's single condition tree. Do not impose an invented rules-per-ruleset or node-count limit that rejects valid grader input; use documented request limits if any and benchmark the supplied contract.

Lower a validated tree to the contest representation:

- Leaf: `{ "fact": <keyword>, "op": <operator>, "value": <decoded JSON value> }`.
- Group: `{ "all": [...] }`, `{ "any": [...] }`, or `{ "not": <condition> }`.
- Compiled rule: original metadata plus `when`, `then`, and `stop`.

The evaluator accepts only the lowered, validated AST. Never execute Python/SQL/JavaScript emitted by a model. There is **no regex operator** in this DSL.

## 5. Fact and literal semantics that must survive compilation

Allowed leaf operators are exactly `eq`, `neq`, `gt`, `gte`, `lt`, `lte`, `in`, `not_in`, `contains_any`, and `is_missing`.

Map text to the complete keyword registry, including each feature's exact event types, scope key, filter, window, current-event inclusion, and empty-history behavior. Similar names or nearby windows are not interchangeable. No custom feature calculation may be invented.

Reserve an internal fact marker, for example `__MISSING__`, outside the registry. A source phrase describing a concept that the keyword table does not define is a valid leaf using that marker. Retain the original phrase separately for internal diagnosis if useful. Resolve it to the evaluator's missing sentinel. It may be omitted from public `facts`, as unknown names are not graded. A deliberate undefined concept is **not a compilation failure**.

A generated unregistered keyword is not silently trusted as a new feature. The provider must use a registry keyword or the explicit missing marker. Reject a malformed generated AST and try the fallback. This is distinct from accepting a valid source rule that intentionally refers to an undefined concept.

Preserve these rules:

- JSON booleans are not numbers. Do not coerce `true` into `1`, string `"7000"` into integer `7000`, or null into zero.
- A comparison between a boolean fact and numeric literal is a legitimate rule and normally evaluates false; do not reject it merely because the types differ.
- A mixed-type membership list is legitimate; keep its element order and types.
- All numbers in source rules and numeric facts are whole numbers and can exceed 32 bits. Keep Python integers end to end and test values above 2^53 as well.
- `neq` and `not_in` on a missing/null fact are false; a surrounding `not` makes that false true. Never rewrite `not(eq(...))` into `neq(...)` or `not(in(...))` into `not_in(...)`.
- Empty `all` is true, empty `any` is false, `in []` is false, `not_in []` is true for an applicable present typed fact, and missing/type checks still govern leaves.
- `contains_any` uses NFC normalization and lower-casing **at evaluation time only**. An empty-string element matches a present string. It is not regex or locale-sensitive fuzzy matching.
- The exact text wins over an apparently odd fraud reason or an apparently redundant condition. Do not add event-type checks, conditions, risk heuristics, or freezes that were not stated.

Local validation catches malformed structures, metadata corruption, unsupported generated operators, out-of-registry generated keywords, and explicit contradictions between unambiguous source literals/outcomes and output. It cannot guarantee detection of every plausible but semantically wrong translation. A confidence score or a second LLM agreeing is not proof of correctness. Goldens and differential evaluation are required.

## 6. Bounded fallback and one request deadline

Use a monotonic deadline set when the HTTP request enters the application. Time already spent validating, waiting for sequence gaps, queueing, and preparing persistence is part of that request's budget. The competition's external `/decide` limit is 8 seconds, including compilation.

| Environment setting | Initial engineering cap |
|---|---:|
| `REQUEST_DEADLINE_MS` | `7300` |
| `COMPILER_TOTAL_BUDGET_MS` | `5200` |
| `GEMINI_TIMEOUT_MS` | `2800` |
| `GROQ_TIMEOUT_MS` | `2000` |
| Commit/response reserve | at least `800` ms from the remaining application deadline |

These are starting caps to measure, not speed guarantees. For each compile, calculate `available = min(5200 ms, remaining_request_time - 800 ms)`. If that is non-positive, do not start a provider call. Recalculate remaining time before the fallback. Primary cap is at most 2800 ms, fallback cap at most 2000 ms, and both are bounded by the remaining compiler and request budgets. Give validation and persistence their own time within the total budget. Do not add both provider caps on top of gap waiting.

Make at most **one primary attempt and one fallback attempt** per uncached compilation. Disable automatic SDK retries, retry middleware, and long exponential backoff inside this path. Reuse HTTP clients and connection pools. Any semaphore/concurrency-limit wait is deadline-bounded. No Postgres transaction, session row lock, or sequence-processing lock is held during external model IO. Compilation prepares an immutable artifact; the sequencer activates it only at the correct event turn.

Invoke fallback on primary network/connection failure, timeout, HTTP 429, HTTP 5xx, empty/truncated response, invalid JSON, invalid schema/AST, or an explicit local semantic-validation failure. Auth/model/schema-configuration errors are release-blocking diagnostics; a single bounded fallback can preserve a request, but never hide broken primary setup as a successful preflight. Never invoke a provider to reconsider a fraud decision produced by a valid AST. Do not silently downgrade to loose JSON mode after a schema error.

If both attempts fail or no attempt can finish within the remaining compile budget, return the exact specified `422 {"error":"COMPILATION_FAILED"}` **when this event takes its turn**. This is a degraded contest outcome, not successful compilation. It consumes the sequence number and must be persisted as that event's stable response. A duplicate gets the same 422 without another model call.

After failed `SESSION_START`, the night still exists with the original config/accounts and the supplied ruleset default, but with no compiled rules. After failed `RULES_UPDATE`, retain the previous live ruleset unchanged. A compilation finishing after its event has already committed failure may not retroactively change that session's rules or response. Coordinate deadline exhaustion with the sequencer; never consume an out-of-order event early simply because compilation timed out.

## 7. Safe caching and concurrent deduplication

Hash a deterministic serialization of the **complete exact input ruleset** plus compiler instruction version/hash, AST/transport schema version/hash, keyword registry version/hash, and the complete effective model configuration. Include provider ordering, model IDs, API revision/mode, generation options, and any compiler behavior settings that can affect output. Preserve every string byte/code point and array order; JSON object key sorting is acceptable. The label `rules.version` alone is never the key.

Cache only fully validated immutable compiled artifacts, with provider/model provenance and the original content hash. A primary failure followed by valid Groq output is a successful artifact from Groq. Never cache a transient compiler failure globally as though the text were permanently untranslatable. The event response ledger separately preserves a particular consumed event's failure for duplicate replay.

Deduplicate concurrent compilations of the same cache identity using a bounded single-flight mechanism. Different sessions can share the **immutable compiled artifact**, never mutable session data, responses, histories, balances, sequence counters, locks, or analyst decisions. Each waiter has its own deadline and activation transaction. One disconnected or expired waiter must not corrupt other waiters. Bound and clean up abandoned in-flight entries.

Store successful compile artifacts in Supabase if persistence across Render restarts is needed; a small local LRU can accelerate reads. Redis is not required for this compiler and is not a default dependency. Add it only after evidence identifies a specific performance issue that outweighs another network/service dependency.

## 8. Release evidence

Pass `tests/COMPILER_SCENARIOS.md` with provider mocks, deterministic goldens, both real providers, and the combined fallback path. Record commit, model IDs, effective settings, schema hash, registry hash, request/rule/node counts, cold-cache/warm-cache status, HTTP mode, deadline, elapsed times, and pass/fail counts. Keep keys and full sensitive request bodies out of logs.

Live tests and deployed timings are **PENDING** until actually run with configured keys. Do not label mock tests as live-provider tests or claim hidden-test coverage. The pack is a set of instructions and verification requirements, not evidence that an application has already been built, tested, or deployed.
