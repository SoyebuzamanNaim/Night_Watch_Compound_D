# HTTP and event contract

Sources: `sources/Night_Watch_Problem_Statement.pdf`, §§5–8, pp. 6–12. Read the originals; this is an implementation checklist, not a replacement for the source specification.

## Endpoints and timing

`GET /health` returns HTTP 200 and the JSON object `{"status":"ok"}`. The service must be available over public HTTPS without an authentication or browser gate. The grader allows up to 90 seconds for initial readiness.

`POST /decide` accepts one JSON object and returns its result synchronously. The external timeout is 8 seconds for the entire request, including ordering waits, gap handling and rule compilation. Several isolated sessions may run concurrently, with bursts of about 30 requests. An out-of-order wave has at most 100 ms between deliveries. Every night uses `gap_timeout_ms = 1500`. A late copy of a dropped event arrives at least 4 seconds after its slot was abandoned.

## Common envelope

Every event requires these fields:

| Field | Type and meaning |
| --- | --- |
| `session_id` | String identifying one isolated night |
| `seq` | Integer sequence position, starting at 1 |
| `type` | String identifying a recognized event type |
| `ts` | Timestamp when the event happened |
| `received_at` | Timestamp when the bank received the event |

`SESSION_START` is first and is sent alone; `SESSION_END` is last. Timestamps use `YYYY-MM-DDTHH:MM:SS+06:00`, with whole seconds and valid calendar/time values. `ts` strictly increases with `seq`. `received_at` must not precede `ts`, but it need not follow sequence order and does not drive rule or pipeline behavior. Ignore unlisted extra fields for business behavior, subject to the explicit event-path and payload-identity assumptions in `spec/ASSUMPTIONS.md`.

## Required fields by event

The table lists fields in addition to the common envelope.

| Type | Required fields |
| --- | --- |
| `SESSION_START` | `config` |
| `SESSION_END` | None |
| `RULES_UPDATE` | `rules`, a complete replacement ruleset |
| `LOGIN` | `customer`, `device_id`, `geo`, `success` (boolean) |
| `DEVICE_CHANGE` | `customer`, `old_device_id`, `new_device_id` |
| `SIM_SWAP` | `customer` |
| `PASSWORD_RESET` | `customer`, `device_id`, `method` |
| `BENEFICIARY_ADD` | `customer`, `beneficiary` |
| `TRANSFER` | `customer`, `account_id`, `amount`, `rail`, `device_id`, `geo`, `counterparty`; `memo` is optional |
| `MFS_CASHOUT` | `customer`, `account_id`, `amount`, `agent_id`, `geo`; `memo` is optional |
| `CARD_TXN` | `customer`, `account_id`, `amount`, `card_id`, `merchant`, `entry_mode` |
| `BILL_PAY` | `customer`, `account_id`, `amount`, `biller_category` |
| `SALARY_CREDIT` | `customer`, `account_id`, `amount`, `source` |
| `REMITTANCE_IN` | `customer`, `account_id`, `amount`, `source_country` |
| `ANALYST_VERDICT` | `ref_seq`, `verdict` |

The `customer` block requires `id`, `segment`, `age_band`, `account_age_days`, `last_active_days`, `avg_monthly_out` and `home_geo`. Numeric profile fields are integers, and `avg_monthly_out` can be zero. Each customer owns one configured account, and the customer's profile remains fixed throughout the night. Valid segments are `STUDENT`, `SALARIED`, `BUSINESS`, `ELDERLY`, `EXPAT_FAMILY` and `GENERAL`. Valid age bands are `18-25`, `26-35`, `36-45`, `46-59` and `60+`.

The `counterparty` block requires `account_id`, `bank`, `name` and `first_seen`. The `first_seen` key is **required**, but null is explicitly valid; otherwise its value is a date in `YYYY-MM-DD` format. The `beneficiary` block requires `account_id`, `bank` and `name`. The `merchant` block requires `id`, `category` and `country`. `memo` is optional and may be null. These exceptions override the general rule that a required null value produces `MISSING_FIELD`. An empty string is not a missing value merely because it is empty.

`amount` is positive whole Taka. Do not coerce booleans, fractional numbers or numeric strings into an integer amount. Valid rails are `NPSB`, `BEFTN`, `RTGS` and `INTERNAL`. An INTERNAL transfer's receiver must be another configured A-account. Entry modes are `ONLINE` and `POS`; verdicts are `FRAUD` and `LEGIT`. Fields such as `method`, `geo`, bank/name/category/source and other open strings are not invented enums. Preserve their case and spacing.

The `config` block requires `night_start`, `night_end`, `hold_capacity_per_hour`, `gap_timeout_ms`, `accounts` and `rules`. Each account supplies `account_id`, `customer_id` and its opening `balance`. Incoming ruleset metadata and structure are guaranteed to be well formed; do not impose unsupported input validation. Rule text still needs compilation and may intentionally mention undefined concepts. Validate the compiler's generated AST separately; the guarantee about input does not make model output trustworthy.

## Successful responses

Every successful event response includes `decision`, `reason_codes`, `matched_rules` and `actions`. Valid non-money events return `ACK`, `["NONE"]`, `[]` and `[]`, respectively. Incoming money returns `APPROVE` with `["NONE"]`; outgoing money returns `APPROVE`, `HOLD` or `DECLINE` according to the pipeline.

Every money response requires an exact integer `balance_after` and a faithful human-readable `explanation`. For non-money events, `balance_after` may be omitted or null. A response that reached the rule engine includes every required known feature and built-in fact, with JSON null for a missing value. A response that bypassed the rule engine may omit `facts` or use `{}`. Do not echo `event.*`, disabled-rule-only facts or unused known facts. Extra unlisted top-level fields are ignored by grading, but avoid unnecessary fields.

Reason codes are ordered. `matched_rules` contains rule IDs in evaluation order. `actions` is either `[]` or one object of the form `{"type":"FREEZE","account_id":"..."}`. The fraud-family reasons are `ACCOUNT_TAKEOVER`, `MULE_ACTIVITY`, `SOCIAL_ENGINEERING_SCAM`, `CARD_TESTING`, `DORMANT_REACTIVATION` and `NONE`. System reasons are `ACCOUNT_FROZEN`, `INSUFFICIENT_FUNDS` and `HOLD_CAPACITY_EXCEEDED`. Never ask a model to invent system codes.

## Error contract

| HTTP status | `error` | Required situation |
| --- | --- | --- |
| 400 | `MALFORMED_JSON` | Invalid JSON, or a JSON body that is not an object |
| 400 | `MISSING_FIELD` | A required field is absent or null, except for explicitly nullable fields |
| 400 | `INVALID_FIELD` | A field has the wrong type or an impossible value, such as an invalid amount, timestamp or enum |
| 400 | `UNKNOWN_TYPE` | The event type is unrecognized |
| 400 | `UNKNOWN_SESSION` | No `SESSION_START` has established this session |
| 400 | `UNKNOWN_ACCOUNT` | A money event's source account or an INTERNAL receiver is not configured |
| 409 | `PAYLOAD_MISMATCH` | The same accepted session/sequence identity arrives with a different payload |
| 409 | `STALE_SEQ` | The night already advanced past an unprocessed, abandoned sequence position |
| 422 | `COMPILATION_FAILED` | A valid `SESSION_START` or `RULES_UPDATE` cannot be compiled |

The body is exactly the error object `{"error":"CODE"}`. Each invalid test event has one problem. A 400 changes no state, is not accepted or stored as an event, and consumes no sequence position. A 409 must not overwrite the original accepted event or resurrect an abandoned position.

Compilation failure is different: a 422 consumes its sequence position and is cached for duplicate replay. The expected correct answer would still be ACK. A failed start establishes the session with its config, accounts and default but no active compiled rules; therefore later events do not become `UNKNOWN_SESSION` merely because start compilation failed. A failed update retains the previous ruleset. A duplicate of a processed sequence receives its original result, not `STALE_SEQ`.

## Test-harness grading nuance

Compare the status and every graded field's type, value and order. Do not compare explanation prose literally. Check that every money response includes an explanation, then review whether it faithfully describes the actual decision, rules and facts. Accept only the specification's permitted omitted/null/empty forms. Unknown extra fact names may be ignored; additional defined but unused facts and `event.*` echoes violate the response contract. Never add a fixture-specific response path to the deployed application.
