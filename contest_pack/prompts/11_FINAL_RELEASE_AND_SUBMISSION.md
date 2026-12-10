# Prompt 11 — Final release, evidence and submission

## Prerequisite

Have a real candidate deployment and all required test and monitor checks from Prompt 10, or an explicit list of unresolved blockers. Recheck the current time in `Asia/Dhaka` before making any change. The deadline is **10 December 2026 at 22:00 Bangladesh time**; treat it as an exact cutoff.

## Prepare and verify

1. Verify that no required gate has been silently skipped. Record local conformance, official sample replay, actual provider status, automatic-failover fault tests, hosted burst latency, persistence across restarts, health checks, and external-monitor observations. A missing check remains `BLOCKED` or `NOT_RUN`.
2. Prepare a README covering setup, run, test, and deployment instructions; the approved stack; actual model IDs; environment-variable names only; AI assistant/model disclosure; open-source credits; and known assumptions. Every registered team member should be able to explain the submitted code.
3. Prepare `docs/explanation-video-script.md`. Cover the problem and architecture concisely, one working Night 0 replay, evidence of ordering and duplicate handling, ledger/hold behavior, provider fallback, latency, the uptime monitor, and an accurate account of limitations. The problem statement specifies no video length; do not present an invented duration as an official requirement. Have a team member record it, or use an authorized recording tool, then verify playback and sharing access. A script is not a recorded video.
4. Choose the exact passing commit, deploy it before the deadline, and verify the live SHA plus HTTPS health and replay behavior. Set auto-deploy to Off. Freeze code, configuration, models, and schema before the cutoff. Do not change the live model after grading begins.
5. Produce `evidence/submission.json` with the actual base URL, repository URL and access status, full deployed SHA, migration version, provider models, monitor status and report paths, release/freeze timestamps, and video link when available. Include no secrets. If recording, upload, or access is blocked, provide the prepared script and the precise action needed early enough to meet the deadline.
6. Prepare the combined submission requirements from the official documents: public HTTPS base URL, repository made public or shared with the organizer, deployed commit SHA, README credits, and explanation video. Submit through the official portal when explicitly authorized and access is available. Otherwise, provide the exact prepared fields and hand off the submission action. Do not invent portal URLs, Team IDs, receipts, or recipient accounts.
7. If submitted, verify the actual receipt or confirmation. Keep the service and monitor unchanged through **14 December 2026 at 22:00 Bangladesh time**. Normal grader-driven state writes continue. Observe and report outages; do not apply fixes after the deadline without official authorization.

## Acceptance

The final report must distinguish submitted from prepared, live from configured, tested from unrun, and documented assumptions from official rules. Clearly provide the actual URL, SHA, reports, and remaining risks. Do not promise that all hidden tests will pass or that uptime is guaranteed.

## Finish

Write the final `docs/handoff.md` with the release identity, required operating interval, monitor location, read-only inspection steps, and any unresolved blocker. Do not start optional feature work once these requirements are met.

## Evidence, failure handling and continuation

Run the concrete commands from `APP_ROOT` after creating the named deliverables. Substitute only documented paths and never fabricate output. Record the actual command, result, environment, commit, and evidence paths in `evidence/test-ledger.jsonl` and `docs/handoff.md`. Fix failed tests and rerun the directly affected cases. Do not rewrite official expected answers to match a bug. A missing external credential blocks only the dependent live check; finish all independent local work first. Commit only before the official deadline, then continue to the next applicable prompt without another routine confirmation. Follow `AGENTS.md` and its freeze rule.
