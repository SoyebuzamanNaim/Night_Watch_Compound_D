# Compiler correctness, provider failure, and deadline scenarios

Status: **test specifications**, not test execution results. Convert these into meaningful tests in the application repository. Check date: 2026-12-10. Provider source links and model assumptions are in `spec/AI_PROVIDER_SOURCES.md`; compiler behavior is in `spec/COMPILER_PROVIDER_CONTRACT.md`.

Use three test layers: (1) pure validator/lowering/evaluator tests with exact fixtures, (2) mocked adapter and sequencer tests with controlled clocks/failures, (3) real-provider and deployed timing tests when keys/access exist. A mock pass does not satisfy a real-provider gate.

## A. Authoritative goldens

Read every rule text from `sources/Night_Watch_Night_0.json`. Include both the start ruleset and the full replacement update. Hand-check each expected AST against Rule Language §1.7–1.8. Compare the compiler's canonical AST and deterministic evaluation outcomes. Do not hardcode sample outputs into production behavior.

For the documented `R-ATO-02` example, the condition is an all-group containing `f.mins_since_sim_swap <= 60`, `counterparty.is_new == true`, and an any-group containing `event.amount >= 50000` or `f.out_count_10m >= 1`; decline for `ACCOUNT_TAKEOVER`, freeze true, stop true. The update paraphrase must compile to the same meaning. Do not add an extra event-type leaf merely because the phrase says transfer; applicability of `counterparty.is_new` already comes from its defined fact.

For documented `R-ATO-03`, require both `f.failed_logins_45m >= 2` and `f.mins_since_sim_swap <= 60`, HOLD for `ACCOUNT_TAKEOVER`, freeze false, stop false. The updated rule's features must see earlier history, even when no previous rule referenced them.

## B. Translation and literal matrix

| ID | Input variation | Required assertion |
|---|---|---|
| C01 | Same meaning, outcome first versus outcome last; one versus two sentences. | Same semantics, metadata unchanged. |
| C02 | `at least 50000` / `50000 or more`; `more than 50000`. | `gte` versus `gt`; boundary 50000 distinguishes them. |
| C03 | `no more than 60` / `60 or less`; `less than 60`. | `lte` versus `lt`; boundary 60 distinguishes them. |
| C04 | `is not equal to` versus `it is not the case that ... equals`. | Preserve `neq` versus `not(eq)`; missing facts distinguish them. |
| C05 | `is none of these` versus negation of `is one of these`. | Preserve `not_in` versus `not(in)`; missing facts distinguish them. |
| C06 | Explicit five-level condition tree with nested all/any/not; separate cases for levels 1–4. | All levels accepted and exact tree/grouping preserved after transport lowering. |
| C07 | Empty all-group / empty any-group. | Valid AST; true / false respectively. |
| C08 | Empty `in`, `not_in`, `contains_any` lists on present applicable facts and on missing facts. | Apply the published leaf semantics; do not optimize away missing/type behavior. |
| C09 | Payee-is-new boolean compared to the number `1`; to boolean `true`; to string `"true"`. | Three distinct literals. Boolean–number mismatch is valid and does not match. |
| C10 | Amount compared to string `"7000"`; integer `7000`; null. | No coercion, same as typed evaluator oracle. |
| C11 | Membership list `[1, true, "1", null]` in stated order. | Preserve all elements, types, and order. |
| C12 | Numeric literals `-5`, `2147483648`, and `9007199254740993`. | Exact integers survive model output, JSON decoding, cache serialization, and evaluator. |
| C13 | Quoted `"Cash"`, `" cash "`, `"GROCERY"`, and `""`. | Exact code points/case/spacing; empty string is present. |
| C14 | Quoted Bangla memo text and a quoted Unicode string in decomposed form. | Compiler preserves literal text; only contains_any evaluation applies NFC+lower. |
| C15 | A string containing escaped quote/backslash characters. | Strict JSON decoding gives the intended exact string, not double-escaped text. |
| C16 | `contains any of these, ignoring case` with ordinary words and an empty-string element. | `contains_any`, not regex; empty-string matches any present string. |
| C17 | Undefined risk score or an unlisted history window described in valid English. | Valid explicit missing-fact marker; no invented feature; no automatic compilation failure. |
| C18 | Defined similar windows/features with different scope/current-event inclusion. | Exact registry key selected, no nearest-window approximation. |
| C19 | Freeze omitted versus explicitly requested on decline. | False versus true; no inferred freeze. |
| C20 | Explicit keep-checking versus do-not-check-further. | Stop false versus true. |
| C21 | Same condition but each of six allowed rule reason values. | Exact reason enum, independent of perceived fraud story. |
| C22 | Disabled rule and same-priority rules with nontrivial Unicode IDs. | Compiler preserves flags/IDs; evaluator skips disabled and applies code-point tie order. |

The exact English fixtures should follow the published wording conventions, including numeric digits and explicit group scopes. They are not required to copy sample wording. Goldens must be authored/reviewed independently of the model under test.

## C. Structural and semantic validator failures

| ID | Generated output fault | Required behavior |
|---|---|---|
| V01 | Not JSON, truncated JSON, fenced prose, null/empty content. | Reject; bounded fallback; no partial artifact activation. |
| V02 | Missing enabled rule, duplicate ID, invented ID, or changed metadata. | Reject or preserve application-owned metadata as designed; never silently drop/add executable rules. |
| V03 | Unknown operator such as regex or arbitrary generated function. | Reject. |
| V04 | Invented keyword rather than registry key or explicit missing marker. | Reject generated AST and fall back; source undefined concept itself remains valid. |
| V05 | Cycle, missing child, duplicate node ID, unreachable node, multiple roots. | Reject before recursive evaluation. |
| V06 | NOT with several children, mixed leaf/group fields, or depth beyond permitted source grammar. | Reject. |
| V07 | Missing outcome/stop, invented decision/reason, freeze true on non-decline. | Reject. |
| V08 | `value_json` decodes to non-JSON constants or silently rounded large integer. | Reject; preserve exact source literal. |
| V09 | Provider changes an unambiguously checked number/string/outcome. | Explicit semantic failure triggers fallback. |
| V10 | Legitimate type mismatch, empty group, redundant condition, unexpected reason, or undefined source fact. | Accept valid semantics; no “helpful correction.” |
| V11 | Schema-valid but plausible wrong feature/grouping not caught by local checks. | Golden/differential corpus exposes the defect; do not claim runtime validation catches every such case. |

## D. Provider and cache orchestration

| ID | Scenario | Required assertion |
|---|---|---|
| P01 | Gemini succeeds with valid artifact. | Exactly one primary call, no Groq call. |
| P02 | Primary network error / timeout / 429 / 5xx. | One bounded Groq call if time remains; no hidden retries. |
| P03 | Primary invalid JSON/schema/semantic validation. | Groq receives the same source contract and returns independently validated output. |
| P04 | Primary fails; Groq valid. | Cache only successful Groq artifact with provenance. |
| P05 | Both providers fail. | Exact compilation failure; no partial rules, no guessed ACK. |
| P06 | Auth error / unavailable model / rejected schema. | Clear configuration diagnostic; release cannot claim both-provider readiness. |
| P07 | Same version, different text/priority/enabled/default. | Different complete-content cache identities; correct artifacts. |
| P08 | Same text, changed compiler/schema/registry/model settings. | Old artifact not reused under new identity. |
| P09 | Identical complete cache identity requested concurrently. | One shared compile in that process, bounded waiter deadlines; immutable artifact only. |
| P10 | Two sessions reuse the artifact but have different balances/history. | Decisions/session state remain isolated. |
| P11 | Transient failed compile followed by a separate valid new event using same rules. | No globally poisoned negative cache; provider may be tried afresh. |
| P12 | Already consumed failed event is duplicated. | Same persisted 422, zero new provider calls. |
| P13 | Cache hit after process restart via durable storage. | Schema/registry/model identity verified before reuse. |
| P14 | Ordinary TRANSFER/CARD_TXN or other non-rules event. | No provider call regardless of decision complexity. |
| P15 | One single-flight waiter disconnects/expires. | Other eligible waiter not corrupted; no mutation after committed failure. |
| P16 | Empty rules list or all rules disabled. | Valid empty executable artifact, original default/metadata preserved, no provider call required. |

## E. Sequence and failure-state integration

1. Force `SESSION_START` compilation failure. Assert its seq is consumed, config/accounts/default are retained, and future rule-engine events use that default with no rules. Replay the exact event: the same 422 returns with no recompile.
2. Start successfully, process events, then force `RULES_UPDATE` compilation failure. Assert the old complete ruleset and accumulated history remain. Replay the failed update: identical failure, no second attempt.
3. Deliver an update ahead of a missing seq. Compilation may prepare an immutable artifact but activation and final event consumption wait for the sequencer's documented gap policy. It must not affect earlier events.
4. Allow a provider to finish after the compiler deadline and after that event's 422 is committed. Assert no retroactive activation, decision change, or response-ledger rewrite.
5. After a successful update, evaluate a newly referenced feature that requires pre-update history. Assert complete night history is available.
6. Test all-failure state transitions in a transactionally realistic store, then restart the app and replay duplicates to prove durable semantics.

## F. Deadline evidence

Use fake monotonic time for repeatable unit cases and real clocks for integration measurements. Start the deadline at request ingress. Include controlled sequence-gap wait, concurrency-semaphore wait, provider IO, response parsing, local validation, DB commit, and serialization. Do not measure only the HTTP call to the model.

- With ample remaining time, prove caps of at most 2800 ms primary, 2000 ms fallback, 5200 ms total compiler, and 7300 ms application request budget with at least 800 ms commit/response reserve.
- After an artificial 2200 ms gap wait, prove fallback receives only the actual remaining budget, not a fresh 2000 ms if that would exceed the request deadline.
- With less than the reserved time remaining, prove no new provider call starts and the sequencer resolves failure at the proper turn.
- Under primary timeout and delayed fallback, prove there is no SDK retry sleep and no open DB/session lock across model IO.
- Test the largest available complete ruleset and five-level tree through both actual providers. Record output-token truncation as failure, not partial success.
- Test cold local cache, warm local cache, durable-cache reuse after restart, and concurrent distinct/identical compiles.
- Measure deployed `/decide` at the public Render URL after initial service readiness, with real Supabase and primary/fallback separately. Also record first-start health behavior under the deployment test plan.

Treat the caps as engineering starting values. If measured performance cannot meet the external 8-second contract, optimize prompts/schema/token volume, connection reuse, or model choice before freeze and rerun correctness. Never claim that a provider throughput figure proves the application meets its deadline.

## G. Evidence record and honest status

For each real run save: UTC timestamp, commit hash, test case/corpus revision, provider/model ID, exact API mode/revision and settings, schema/registry/compiler hashes, rule/node/input-token/output-token counts when available, cache status, attempt count, latency breakdown, expected result, observed result, and pass/fail. Redact secrets and avoid raw authorization headers.

Initial status in this ZIP:

| Gate | Status |
|---|---|
| Public provider docs reviewed | Completed in prompt-pack preparation |
| Application compiler implemented | PENDING — coding agent must implement |
| Mock/validator/sequencer tests run | PENDING — specifications only |
| Gemini key/model/schema live probe | PENDING — key not provided to pack author |
| Groq strict-schema live probe | PENDING — key not provided to pack author |
| Real corpus accuracy and full deadline | PENDING |
| Render + Supabase deployed fallback smoke | PENDING |

Do not replace PENDING with PASS without actual evidence. Do not describe these scenarios as proof that hidden grader tests have passed.
