# Prompt 12 — Resume an interrupted run or triage a failing gate

This is a utility prompt, not a new build phase or permission to change a frozen submission.

1. Read the application's `AGENTS.md`, `docs/handoff.md`, and `evidence/test-ledger.jsonl`. Check `git status` and the actual current time. Keep `PACK_ROOT` and `APP_ROOT` accurate. Reuse completed work; do not restart from scratch.
2. After **10 December 2026 at 22:00 in Asia/Dhaka**, perform only read-only inspection, monitoring, and truthful reporting unless an official written exception exists and the user authorizes the change. Preserve the frozen release even if a bug is found.
3. Before the deadline, identify the earliest unfinished required gate and its concrete remaining failure. Inspect the diff and the latest failure evidence. Fix only the code and tests related to that failure; do not broaden the work without a specific unresolved risk.
4. Recheck provider, database, or readiness status only if their state has changed or the failure concerns them. Never print keys. If a credential or access handoff is needed, complete all independent work and present the exact blocked operation and prepared values.
5. Rerun directly affected tests, update the ledger and handoff, commit before the deadline, and continue the existing sequence. Do not turn failed tests into skips or claim that a different local SHA is the deployed SHA.
6. If the remaining time cannot accommodate all work, prioritize exact HTTP behavior, ledger correctness, event ordering, feature correctness, and a stable submission. Report what remains incomplete. Do not hardcode answers, fabricate outputs, or temporarily disable tests to claim completion.

## Evidence, failure handling and continuation

Run the concrete commands from `APP_ROOT` after creating the named deliverables. Substitute only documented paths and never fabricate output. Record the actual command, result, environment, commit, and evidence paths in `evidence/test-ledger.jsonl` and `docs/handoff.md`. Fix failed tests and rerun the directly affected cases. Do not rewrite official expected answers to match a bug. A missing external credential blocks only the dependent live check; finish all independent local work first. Commit only before the official deadline, then continue to the next main prompt without another routine confirmation. Follow `AGENTS.md` and its freeze rule.
