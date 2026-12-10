# Prompt 10 - Deploy the tested candidate on Render Free and verify it live

You are continuing the Night Watch implementation in the existing contest repository. Read `AGENTS.md`, the handoff, the test ledger, the previous prompt's result, `deployment/RENDER_SUPABASE_UPTIME.md`, `deployment/REDIS_DECISION.md`, `deployment/.env.example`, and `spec/INFRA_SOURCES.md`. Read the source PDFs if a contract detail is unclear. Follow the user's confirmed stack and budget.

## Objective

Deploy the tested API as **one Render Free Web Service**, use **Supabase Postgres** for durable state, configure **external UptimeRobot Free monitoring**, and produce evidence from the real HTTPS URL. Gemini is primary and Groq is the automatic compiler fallback. Redis remains disabled unless the earlier measured decision justified it.

This prompt authorizes completion of the already requested free deployment work using available access and already authorized provider quota. It does not authorize activating billing, buying credits, increasing spending limits, paid upgrades, a different database, third-party messages, submission-form changes, or edits after the contest deadline. If an essential account/key is missing, finish all available preparation and provide the exact manual handoff; never claim completion of an unobserved action.

## Preconditions

1. Inspect the current commit and working tree; preserve team work. Identify the actual candidate SHA rather than assuming `main` is ready.
2. Review the evidence from earlier prompts. Repair blocking contract, ledger, ordering, compiler, or recovery failures before declaring a production candidate.
3. Check the current Bangladesh time. Submission closes at **2026-12-10 22:00 +06:00**. After that cutoff, do read-only inspection and report the freeze constraint; do not deploy a new contest version.
4. Inspect available skills/connectors/CLI access and use relevant documented capabilities. Do not pretend a Render, Supabase, or uptime skill exists if it is absent.

## Work

### A. Make the deployment reproducible

- Create or verify the repository's locked dependency/build configuration and Render Blueprint. Set `plan: free`, one instance, `autoDeployTrigger: 'off'`, and `healthCheckPath: /health`.
- Use the tested Python version. Native startup is `uvicorn app.main:app --host 0.0.0.0 --port "$PORT" --workers 1`; use the actual tested build command matching the repository's dependency lock.
- Do not rely on paid `preDeployCommand` or Render Free shell access. Apply reviewed migrations from the authorized development environment or Supabase SQL Editor, then verify the migration version. Startup validates and recovers; it never resets tables.
- Copy the actual Supabase Session pooler hostname/username/5432 URL and configure verified TLS. Keep all credentials in secret settings; no placeholders may reach the actual deployment. Redact connection URLs, passwords, and authentication headers from logs, screenshots, and evidence.
- Validate both real provider model IDs and credentials with bounded smoke tests. A fallback configuration is not proven until tests exercise it. Recompute the remaining request budget before each provider call, reserve commit/response time, and bound SDK retries; fallback does not start a new deadline.
- Make health readiness truthful and the required body exact. No model calls, self-pings, or mutable test sessions from `/health`.

### B. Deploy the candidate

- Create or use the user's authorized service without replacing unrelated resources.
- Match the database region where practical. Explicitly select Free; never accept a paid default.
- Deploy the intended commit, inspect build/start logs, and read the live deployed SHA.
- Test the real public HTTPS base URL. Do not report a local server, preview URL, mock response, or suggested URL as the deployed service.

### C. Configure a real external monitor

- Use UptimeRobot **Free Keyword monitoring** for GET `/health`, with a **5-minute** interval and keyword `"ok"` expected present. Ordinary HTTP monitor GET selection can be paid; the Free Keyword monitor is the documented GET route.
- Use the account's existing alert contact. Do not buy credits or add new third-party contacts.
- Record the actual monitor identifier/configuration and successful observed checks. Confirm the requested URL and method. Observe the next scheduled check while continuing other useful work, without a long blocking sleep.
- Explain precisely: the monitor observes health and can prevent normal idle spin-down while its requests arrive; it does not guarantee uptime, override quotas, or extend the eight-second decision deadline. Do not use ChatGPT automation, GitHub Actions cron, app self-ping, or a laptop loop instead.

### D. Run hosted verification

Execute the pack's replay tool according to its `--help`, using the actual service URL and a fresh test session identifier. Run Night 0 and the project's essential API/concurrency/gap/duplicate/ledger tests. Compare graded fields, HTTP status, strict JSON types, and array ordering. Accept non-money `balance_after` omitted/null, bypassed-rule `facts` omitted/`{}`, and unknown-keyword facts absent/null; ignore unlisted response fields. Require a faithful explanation string for every money event without demanding identical reference prose. For an application duplicate, require its own exact previously stored status/body, including the original explanation. Capture every mismatch rather than only a pass count. Measure each hosted request, including the slowest response in a concurrent wave.

Verify real provider compilation separately from mocked fallback fault injection. Before final freeze, restart the candidate and confirm durable replay and continuation of an existing test session. Avoid modifying production secrets to simulate failure.

Inspect the Render workspace's remaining free hours, bandwidth and build allowance. Read the actual service plan and compare it with the approved Free choice. Ensure the monitor continues independently of the development computer.

Use `deployment/REDIS_DECISION.md` only if a measured bottleneck remains. Do not add Redis as a default checklist item.

### E. Record the result and hand off to final submission

Write an evidence entry with:

- Candidate and deployed SHA, actual base URL, plan and region.
- Database schema version and connection-mode verification without secrets.
- Actual Gemini/Groq model IDs and smoke-test/fallback-test report paths.
- Hosted Night 0 and other relevant test outcomes, request timings, and failures.
- Restart-recovery result.
- Uptime monitor identifier, URL, type, interval, and observed check times.
- Auto-Deploy Off verification.
- Any incomplete or blocked item with an exact action required from the user.

Proceed to the pack's final submission/freeze prompt. Keep the API unchanged and online through **2026-12-14 22:00 +06:00**. Do not announce submission itself unless the authorized submission step is actually completed.

## Acceptance gates

The step is **PASS** only when the real service and monitor exist, the required hosted tests have evidence, restart recovery is verified, the deployed SHA is identified, and no unresolved failure is hidden. A missing credential/account produces **BLOCKED** for that operation, with completed preparation retained. A failure produces **FAIL** with the failing response or log evidence and the next concrete repair. Do not replace these states with “should work.”

Return a short result explaining what changed, what was observed, the evidence paths, and remaining blockers. Never include secrets. Do not claim hidden-grader success or guaranteed uptime.
