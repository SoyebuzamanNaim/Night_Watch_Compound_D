# Explanation video script

Status: prepared script; no recorded video or sharing link is claimed. Use the final release identity and observed hosted evidence before recording. The official problem statement does not prescribe a video duration.

## Opening

“We built Night Watch as a synchronous banking-event API. It exposes GET /health and POST /decide. Each simulated night has its own session, accounts, rules, history and sequence cursor.”

Show the final repository URL, actual deployed base URL and deployed commit. Until a hosted candidate is verified, label any demonstration clearly as localhost with Supabase or local PostgreSQL.

## Architecture

“Gemini translates the desk’s English rules into a small, validated condition tree. Groq provides a bounded fallback. These models run only for session starts and rule replacements. Every fact, payment decision, hold, freeze and explanation then comes from deterministic Python.”

Show `app/compiler`, `app/features.py`, `app/rules.py` and `app/ledger.py`. Explain that metadata comes from the input, undefined concepts resolve to missing, and schema validity alone cannot prove translation correctness. Mention the actual final model IDs and the failures retained in provider evidence.

## Real replay

Run the original Night 0 fixture through `contest_pack/tools/replay_night.py` against the actual verified target. Show its seven outcomes, client dispatch order `[1,2,4,3,5,6,7]`, the held transfer, available balance 65000 and four required facts. Explain that the newly introduced rule sees earlier failed logins. Open the report and identify whether compilation was cold or cached.

“Sample replay is one short practice night. It does not demonstrate hidden-test success.”

## Ordering and durable money

“Out-of-order events wait without blocking earlier arrivals. Missing positions use the documented 1500 ms gap policy. Identical duplicates share one result and do not debit twice. PostgreSQL atomically stores the financial state, sequence progress, history and exact response.”

Show the concurrent duplicate test, competing debits and gap/stale tests. Demonstrate a held INTERNAL transfer: the sender’s available balance falls immediately; the receiver is credited only after LEGIT. A repeated verdict has no second effect. Show restart replay from the same database.

## Timing and failures

Show the actual final load report: environment, p50, p95, maximum, timeout count and failed checks. Show separate compiler/queue/gap/database timing evidence. Explain that the HTTP deadline includes queueing, compilation and commit, and that timed-out monetary plans are discarded. Do not present local measurements as Render measurements.

“Provider errors remain visible. There is no silent all-approve or all-decline fallback. Compilation failure returns the specified consumed 422 transition.”

## Operations and limitations

Show the actual Render Free plan, Singapore region, deployed SHA and Auto-Deploy Off. Show the real UptimeRobot Free Keyword monitor, five-minute interval, target /health and observed scheduled checks. If either remains unavailable, explicitly state that it has not been completed.

“Redis remains disabled in the decision pipeline because no useful end-to-end improvement has been established. The separately requested Upstash SDK client does not hold authoritative bank state.”

Mention provisional policies A1–A3, actual provider quota/quality limitations, the registered team’s responsibility to understand the code, and OpenAI Codex/library credits. State the release freeze at 10 December 22:00 Dhaka and required unchanged availability through 14 December 22:00.

## Recording checklist

- Use synthetic test data and hide all secret files, authentication headers and dashboard keys.
- Record the actual working candidate and its observed results; a script is not evidence of deployment.
- Verify audio, full playback and the final frame.
- Upload to the authorized destination and verify organizer sharing access.
- Put only the actual video link and verified evidence in `evidence/submission.json`.
