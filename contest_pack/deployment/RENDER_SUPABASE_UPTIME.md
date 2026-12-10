# Render Free + Supabase + external uptime monitoring

Checked against official documentation on **2026-12-10**. This is the deployment runbook for the approved design. It records a plan; it is not evidence that an app, account, monitor, or database has already been provisioned.

## 1. Approved choices and deadlines

| Component | Choice |
| --- | --- |
| HTTP service | One Render **Free Web Service**, native Python, FastAPI, one Uvicorn worker |
| Database | The user's Supabase Postgres project; no paid upgrade is authorized |
| Compiler | Gemini primary, Groq automatic fallback, validated AST and shared request deadline |
| Execution | Deterministic Python rule evaluation and ledger operations |
| Monitoring | One external UptimeRobot **Free Keyword monitor**, which issues GET requests |
| Cache | Bounded in-process compiled-rule cache plus durable Postgres cache; Redis disabled initially |

All contest times below are Bangladesh time, **Asia/Dhaka, UTC+06:00**.

- Submission and code/deployment deadline: **10 December 2026, 22:00**.
- The problem statement describes evaluation through **12 December, 22:00**.
- The general rulebook requires the API to remain online and unchanged until **14 December, 22:00**. Follow this longer interval unless an official clarification replaces it.
- Finalize the deployed commit, configuration, provider model choices, and database schema before the deadline. Record the deployed SHA and disable automatic deployment. Continue normal API processing and health monitoring during evaluation; do not modify the submitted implementation.

Contest sources: `sources/Night_Watch_Problem_Statement.pdf`, pp. 6, 15; `sources/Byte-City-Rulebook.pdf`, pp. 5-6. Check any supplied Participant Guidelines and official announcements as described in the pack's requirements documents.

## 2. The four different timers

| Timer | Meaning | What it does not mean |
| --- | --- | --- |
| Grader health readiness: up to 90 seconds | Initial readiness before the first night | Extra time for every decision |
| Grader `/decide` limit: 8 seconds | Total response time, including queueing, gaps, compilation, database work, and transport | Eight seconds for each provider independently |
| UptimeRobot Free interval: 5 minutes | An external observation of `/health` | Continuous proof that `/decide` works |
| Render Free idle interval: 15 minutes | Inbound inactivity can cause spin-down | A guarantee against restarts or suspension |

Render describes an approximately one-minute wake-up. Regular external GETs can prevent the ordinary inactivity condition while they arrive, but cannot guarantee availability, reserve capacity, repair code, or override platform limits. Render's own article describes this keep-awake effect. Use the monitor for real health observation and alerts, within both providers' rules. [R1, R2, U1, U2]

Sources and verified URLs are in `spec/INFRA_SOURCES.md`.

## 3. Prepare access and the concrete deployment

Before external actions, inspect what is actually available: the new contest GitHub repository, Render account/workspace, Supabase project, provider keys, and UptimeRobot account. Use existing authorized access. Prefer a suitable connected tool or CLI; use a browser skill only when that is the available method.

Do not request secrets in chat or commit them. Configure secrets through the user's local environment or the provider's secret fields. No usable API keys are supplied by this ZIP. Candidate model IDs in the template still require verification against the user's actual account and full compiler tests.

Record these non-secret facts in deployment evidence:

1. Repository URL and branch.
2. Exact candidate commit SHA.
3. Supabase project region and current plan.
4. Render service region, plan, and remaining monthly allowances.
5. Provider model IDs actually tested and quota status, without keys.
6. Intended base URL after Render assigns it; never invent one.

Do all local build and test preparation before an access handoff. If login or account access is missing, use the manual handoff in section 9 and mark the corresponding step **BLOCKED**, not deployed.

## 4. Supabase setup

### Connection

In the existing Supabase project, open **Connect**, select **Session pooler**, and copy the actual connection string. Use the **5432** session endpoint for this persistent backend. Copy its hostname and username exactly; the pooler hostname cannot reliably be derived from the region. Encode reserved characters in the password when placing it in a URL. [S1]

The shared session pooler is IPv4 compatible and supports prepared statements. The direct endpoint normally needs IPv6; the transaction pooler on 6543 has different prepared-statement/session constraints. Do not switch pool modes merely to bypass a connection error. [S1, S2]

Configure TLS with certificate verification. Download the project's server CA certificate, add it to Render as a secret file named `supabase-ca.crt`, and use the driver's tested `verify-full` configuration. Render exposes that file at `/etc/secrets/supabase-ca.crt`. A local development connection needs its actual local certificate path instead. [S3, R6]

### Migrations and durability

Run the repository's tested migration command against the intended project before first deployment. Record the command and migration version. Use the connection method supported by that migration tool; direct connectivity from an IPv6-capable local environment or the Supabase SQL Editor can apply the reviewed SQL when appropriate. Do not assume a transaction-pool endpoint can perform arbitrary migration operations.

Render Free does **not** provide the paid `preDeployCommand` facility. Apply migrations from the authorized development environment, an explicitly configured CI job, or Supabase SQL Editor, then verify them. The service's startup should validate the expected schema and recover state; it must not reset tables or delete prior sessions. [R4]

Required application invariants:

- Persist session configuration, processed event history, sequence progress, gap decisions, ledger/hold/freeze state, compiled-rule versions, and response cache as designed in the core prompts.
- Enforce a unique `(session_id, seq)` identity. Commit the event's state change and exact cached HTTP status/body in one transaction before completing the response.
- Recover from Postgres after process restart. Memory and Redis are never the only record of accepted events.
- Use a small async pool initially: minimum 1, maximum 5. Measure before increasing it; this is a starting configuration, not an official capacity guarantee.
- Never reserve a database connection or transaction while waiting for a missing sequence or an AI provider. Hold locks only around the atomic work that needs them.
- Keep application tables private to the backend; do not create public Data API access for the contest ledger.
- Do not purge evaluation sessions or response records during the required online interval.

For a fresh project, Singapore is a reasonable shared region. If the project already exists elsewhere, choose the closest practical Render region and measure latency; do not silently recreate the database. Both services list Singapore. [R3, S4]

## 5. Render service settings

Create **Web Service**, connect the contest repository, and use the tested application root. Select **Free**, explicitly; a default paid selection is not authorized.

| Setting | Value |
| --- | --- |
| Runtime | Python |
| Region | Match the Supabase region where practical; Singapore if both were created there |
| Plan | `free` |
| Instances | 1 |
| Build command | `pip install -r requirements.txt` using the project's pinned dependencies |
| Start command | `uvicorn app.main:app --host 0.0.0.0 --port "$PORT" --workers 1` |
| HTTP health-check path | `/health` |
| Auto-Deploy | Off for the final submitted version; this runbook uses Off from creation and manual candidate deploys |
| Public URL | Render-assigned HTTPS `onrender.com` base URL |

Pin the Python version that actually passed local and hosted tests. If the project uses a different locked dependency format, replace the build command with its tested lockfile-aware command and record the choice; do not maintain contradictory build instructions.

Render requires binding on `0.0.0.0`; its `PORT` environment variable is the intended HTTP port. Do not use `--reload`. One async worker can handle concurrent clients while the session dispatcher preserves ordering. Multiple workers would have separate process-local state. [R5, F1]

If the coding agent generates `render.yaml`, use the current field **`autoDeployTrigger: 'off'`**, `plan: free`, and `healthCheckPath: /health`. The older `autoDeploy: false` is an alias; do not include both. Do not add an unnecessary Render database, persistent disk, worker service, or paid pre-deploy job. [R4]

Add the values from `deployment/.env.example` securely. Fill both API keys and verify both model IDs. Implement automatic Groq fallback for primary-provider errors, timeout, and malformed or invalid AST output. Attempt fallback only when enough request budget remains; if valid compilation cannot finish in time, return the specified HTTP 422 and apply its documented session/update semantics. Do not grant each provider a new eight-second window or permit SDK retries to escape the shared deadline. The sample timeout values are tunable starting caps, not guarantees.

No provider key or database password belongs in a public response, log, frontend bundle, repository, screenshot, or submission video. Redact connection URLs and authentication headers from errors and evidence. `/health` returns exactly `{"status":"ok"}` when ready. Keep health requests inexpensive and avoid model calls from that route.

## 6. External UptimeRobot Free monitor

Use **Keyword**, not a paid API monitor. UptimeRobot's ordinary HTTP monitor defaults to HEAD, and its documented manual GET selection is paid. Its **Keyword monitor uses GET on every plan, including Free**. This gives the required external GET without changing the user's budget. [U2]

1. Sign into the user's UptimeRobot account, staying on **Free**.
2. Choose **Add New Monitor** and monitor type **Keyword**.
3. Name it `Night Watch API health`.
4. Set the URL to the actual public `https://<assigned-service>.onrender.com/health`.
5. Set the interval to **5 minutes**.
6. Require keyword **`"ok"`** to be present. Include the quotation marks if the UI accepts them. This matches the JSON string independently of optional whitespace around the colon. If the UI represents the phrase without quotes, verify its actual matching behaviour.
7. Use the account's existing email/push alert contact. Do not add third-party recipients or purchase SMS/call credits.
8. Save the monitor and inspect the first successful check. Confirm GET `/health` in the app logs or monitor details, then record a later scheduled successful check while other work continues.

Free currently includes 50 monitors at five-minute intervals. This design needs one. Exact JSON/status correctness is tested separately by the replay/verification tools; a keyword monitor alone is not a contract test. [U1, U2]

Do not use ChatGPT reminders, GitHub Actions cron, an in-service self-ping, or a temporary loop on the developer's laptop as the uptime mechanism. The monitor must live outside the service and remain active when the laptop is closed. Do not create extra accounts or high-frequency check storms to avoid limits. [U3]

## 7. Hosted verification before submission

Carry out these checks against the **actual HTTPS service**, with isolated test session IDs and recorded evidence. None is considered passed merely because the corresponding code exists.

1. Confirm `/health` returns HTTP 200 and the exact required JSON, with no auth or browser challenge.
2. Run the supplied Night 0 replay. Compare HTTP status, graded fields, strict value types, and ordered arrays. Accept documented optional forms: non-money `balance_after` omitted/null, bypassed-rule `facts` omitted/`{}`, and unknown-keyword facts absent/null. Ignore unlisted response fields. Require a faithful explanation string on every money event, without demanding the reference's exact prose. Record the candidate SHA and report path. Duplicate replay is different: it must return the application's own exact previously stored status/body, including its original explanation.
3. Run the project's meaningful concurrent-session, duplicate, ordering/gap, and ledger tests against the hosted candidate. Track each request's elapsed time, especially the final response in a rush wave.
4. Exercise real Gemini compilation and real Groq compilation individually using the provider smoke test, then test the automatic fallback logic with injected failures in the local test harness. Do not break production credentials just to force fallback.
5. Before final freeze, restart the candidate and prove that a known duplicate returns its earlier cached answer and an ongoing test session continues from durable state. Render Free lacks shell access; use the dashboard restart and external probes where needed.
6. Verify that UptimeRobot is checking the correct deployed URL, shows the configured interval, and has observed successful scheduled checks. Keep its evidence separate from decision latency evidence.
7. Inspect workspace free-hour balance, build allowance, and bandwidth before freezing. Running service hours count even when only the monitor is making requests. Render's 750 monthly free hours are shared across the workspace, and quota exhaustion can suspend the service. [R1]

If a test fails, fix the concrete cause and rerun the affected checks before the deadline. Do not describe hidden tests as passed; no live grader access is provided in the statement.

The current caps are `REQUEST_DEADLINE_MS=7300`, `COMPILER_TOTAL_BUDGET_MS=5200`, `GEMINI_TIMEOUT_MS=2800`, and `GROQ_TIMEOUT_MS=2000`. These are upper bounds. The implementation must recompute the actual remaining time after queue/gap delays, reserve at least 800 ms for commit/response work, and avoid starting a provider call that cannot fit. Measure and tune before freeze.

## 8. Final deployment freeze and monitoring

Deploy the exact tested commit manually, confirm the live SHA, and verify Auto-Deploy is **Off**. Dashboard deployment of a specific commit disables it automatically; CLI/API deployment of a SHA does not, so check explicitly. Finish this before **22:00 on 10 December**. [R7]

Record the base URL, SHA, test reports, migration version, provider IDs, free compute plan, and monitor configuration. Preserve those facts in the submission package before the cutoff. Keep the service and monitor running through **22:00 on 14 December**.

After cutoff, observe health/logs and preserve external evidence. Do not repair a scored deployment by pushing new code, changing model settings, editing configuration, migrating the database, or upgrading compute unless the organizers explicitly authorize it. Report an outage honestly. Normal automated restarts and processing incoming grading events are not a new version of the submitted implementation.

Monitoring does not guarantee uptime: free services can restart; quotas, provider failures, internet routing, and database issues remain possible. Render also documents suspension for unusually high service-initiated external traffic. This plan does not promise to bypass those limits. [R1]

No paid service or upgrade has been selected by this runbook. Use the providers' already authorized quota; do not activate billing, purchase credits, raise a spending limit, or switch plans automatically. If a measured limitation requires a paid option, prepare the exact proposed change and cost for separate user approval.

## 9. Exact manual handoff when account access is unavailable

Complete repository files and local verification first. Then tell the user precisely which operation is blocked, using this checklist:

| Missing access | User action | Evidence to request afterward |
| --- | --- | --- |
| Supabase | Open project, copy Session pooler connection into the local secret store; download CA; apply the reviewed migration SQL or tested migration command | Project region, schema version, successful connection result; no password |
| Gemini/Groq | Add each key and a verified supported model ID to the secure environment | Provider smoke-test status and model IDs; no keys |
| Render | Create Free Web Service with section 5 settings; add secrets and CA file; manually deploy the named commit | Actual HTTPS base URL, live commit SHA, plan/region, health result |
| UptimeRobot | Create the Free Keyword monitor exactly as section 6 | Monitor name/ID or screenshot with URL, interval, and observed status; no account token |

If a required manual browser step is needed, use the environment's documented takeover mechanism. Do not claim a monitor or deployment exists until observed. Resume from the returned evidence, run the hosted checks, and report any remaining blocker explicitly.
