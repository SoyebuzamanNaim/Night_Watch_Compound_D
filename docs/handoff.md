# Night Watch handoff

PACK_ROOT: `/home/naiminator/Codebase/Night_Watch_Compound_D/prompt`

APP_ROOT: `/home/naiminator/Codebase/Night_Watch_Compound_D/night-watch`

## Live release

The API is live at https://night-watch-58zk.onrender.com. GET `/health` returned HTTP 200 with exactly `{"status":"ok"}`. The deployed application SHA is `4c3f04d8ea40a66cf4f3dd129ff0c7a70aacf888`. The public repository is https://github.com/SoyebuzamanNaim/Night_Watch_Compound_D. Later documentation/evidence commits do not automatically deploy.

Render service `srv-dcdbf8gm7kps73b5s9fg` is one **Free** Python service in Singapore, with one worker and one instance. Auto-Deploy is Off. Blueprint `exs-dcdbf4e1egvs73bcfu1g` has autoSync disabled. Unrelated services were not modified. See `evidence/render-deployment.json`.

Supabase uses the actual Session pooler on port 5432 with hostname-verified TLS and schema `night_watch`, version 1. Migration and repeat application passed. Startup never resets data. The deployed URL references the committed public CA, whose source and hash are in `docs/supabase-tls.md`.

Gemini `gemini-3.5-flash-lite` is primary; Groq `openai/gpt-oss-120b` is fallback. Each has a 2500 ms cap, sharing a 5200 ms compiler budget and a 7300 ms ingress deadline with an 800 ms commit reserve. Models compile rules only.

Upstash Free database `night-watch-compound-d` is active in `ap-southeast-1` (Singapore). MCP and the requested JavaScript client both returned PONG. Actual REST credentials are in ignored mode-0600 `.env` and `.env.secrets`. Python keeps `ENABLE_REDIS=false`; no useful end-to-end improvement benchmark has run.

## Observed checks

- Final application suite: **496 passed**, including two real Supabase integration tests, no skips. Ruff and compileall passed. See `10-final-tests-1796912934.txt` and the test ledger.
- Pack checks: 17 passed, with 49 features, eight built-ins, 66 leaf vectors, eight condition vectors and 30 replay-client self-tests. These are separate from application tests.
- Hosted Night 0: first run 6/7, fresh retry **7/7**, maximum 4911.064 ms. Exact duplicate replay passed 7/7; replay after the first process replacement passed 7/7. Reports retain every initial failure. The held transfer's 65000-Taka balance and four-fact explanation were manually reviewed as faithful.
- Hosted deterministic load: **555/555 HTTP 200**, five sessions with 100 history events each and a 30-request reversed/duplicate burst. p50 205.939 ms, p95 484.289 ms, maximum 1434.045 ms; no eight-second timeouts. The first client's launch span exceeded the 100 ms gate; correcting client scheduling and repeating the entire baseline passed. See `load-render-empty*.json`.
- Full hosted provider load: **FAIL**, 645 requests, 635 HTTP 200 and 10 HTTP 422; 20 failed oracle checks arose from failed rule updates and their later expected hold decisions. Cold/warm starts and deterministic phases passed. Maximum 5062.196 ms; no eight-second timeouts. See `load-render-full.json`.
- Provider corpus: V2 Gemini passed 9/15 at its historical 2800 ms cap; the selected 2500 ms cap was not revalidated across that entire corpus. Final V2 Groq 120B passed 13/15 at 2500 ms, with two timeouts and no semantic mismatches among successful artifacts. All 13 eligible warm cases passed. Provider readiness remains partial.
- Real fallback probe passed: an injected 2500 ms primary timeout followed by real Groq compilation, with 1500 ms simulated queueing, completed in 6120.897 ms and matched the independent AST golden. This was a development-host compiler probe, not hosted HTTP or financial commit proof. See `fallback-live-final.json`.
- Secret scanning found no unexpected credentials in workspace files or any Git blobs, including unreachable objects. Env files are ignored, untracked and mode 0600. Credentials previously pasted in chat were exposed there; provider-side rotation remains recommended. The scan cannot prove absence from all external systems.

## Monitoring and freeze

UptimeRobot Free Keyword monitor **804980926** performs GET `/health` every 300 seconds and alerts when `"ok"` is missing, using the account's existing email contact. Two successful checks were observed in separate 300-second buckets: 560 ms and 527 ms. See `evidence/uptime-monitor.json`. The user's redundant HTTP monitor 804980912 was corrected away from the root 404 URL and paused; the supported Free Keyword GET monitor remains active.

Stop all code, configuration, model and schema mutations at **10 December 2026, 22:00 Asia/Dhaka (16:00 UTC)**. Keep the service unchanged and online through **14 December 2026, 22:00 Asia/Dhaka**. External monitoring observes health and may prevent idle spin-down while requests arrive; it does not guarantee uptime or override quotas. Do not add self-pings or laptop/GitHub cron loops.

## Remaining work

1. Concurrent cold rule compilation is not reliable enough to mark the full gate passed. Retain actual 422 failures and unchanged independent goldens. Groq's observed 8000-token/minute quota constrains distinct cold compilations. No paid upgrade is authorized.
2. Both same-SHA process replacements passed recovery checks. Open-session exact wire-body replay, continued balances (79993 → 79992 → 79990), a missing-sequence gap and late-event 409 passed; see `evidence/hosted-recovery.json`.
3. Two scheduled monitor observations are recorded. Remaining workspace Free hours, bandwidth and build allowance require a Dashboard check; native MCP exposes no account allowance endpoint. The actual service plan is verified Free.
4. `docs/explanation-video-script.md` is prepared, but no recording, upload, playback verification or sharing link exists. A registered team member must record the actual release and limitations, verify playback/access, and add the real link to `evidence/submission.json`.
5. Submission fields are prepared. No portal URL, Team ID or receipt was supplied. Form submission and organizer communication were not authorized or performed. Submit the actual base URL, public repository, deployed SHA, README credits and verified video before the deadline.

After the cutoff, inspect health, Render service/deploy/logs and monitor 804980926 read-only. Do not trigger deployments, change secrets/models/schema or push late fixes. Normal grader-driven database writes continue. Actual commands, statuses and artifacts are in `evidence/test-ledger.jsonl`; failures remain visible.
