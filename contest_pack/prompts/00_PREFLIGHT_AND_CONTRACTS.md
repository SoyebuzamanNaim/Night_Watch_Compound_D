# Prompt 00 — Establish facts, deadline, access and interfaces

## Inputs

Read `AGENTS.md`, `DECISIONS.md`, `spec/ASSUMPTIONS.md`, `spec/API_CONTRACT.md`, `spec/ARCHITECTURE.md`, all four original sources, and the specialized conformance, provider and deployment documents. Check the sources' SHA-256 hashes against `sources/SOURCE_MANIFEST.json`. Do not reuse a previous project's assumptions or team size.

## Do the work

1. Read the actual current time and convert it to Asia/Dhaka. At or after **10 December 2026, 22:00**, stop implementation and deployment mutations and write a truthful handoff for the frozen submission. Do not imply that the deadline has moved.
2. Establish `PACK_ROOT` and `APP_ROOT`. If a repository exists, inspect its creation time, Git status, remotes and instructions. Use an authorized repository created for this event and preserve unrelated work. Never overwrite the provided attachments.
3. Inventory the Python runtime, Git, database tooling, provider credentials (presence only), Render/Supabase/UptimeRobot access and relevant installed skills. Read the relevant skill instructions. Record only non-secret access status in `docs/access.md`; do not print environment-variable values or database connection strings.
4. Select a tested, supported Python version and pin dependencies consistently with `requirements.txt` and the deployment commands. Keep optional Redis disabled. Do not add paid infrastructure.
5. Write `docs/interfaces.md` defining `ValidatedEvent`, `APIError`, `CompiledRule`/AST, `RuleOutcome`, `SessionState`, `Transition`, `ResponseRecord`, `Repository` and `Compiler`. Assign clear ownership: the compiler translates text to AST; features read processed history; the ledger operates on pure values; the dispatcher orders and persists events; HTTP handlers map outcomes to statuses. Agree on error types and strict number/null behavior.
6. Copy or adapt these execution instructions into the application's `AGENTS.md`. Write `docs/requirements.md`, linking each requirement and test to its source section and referencing the pack's complete matrix. Label provisional choices as assumptions, not official findings.
7. Write a realistic schedule using the actual remaining time. Suggested internal targets are early `/health` deployment, core features completed by 21:20, live verification and freeze by 21:40, and submission by 21:50, all in Asia/Dhaka. Adjust these targets to the time available; they are planning targets, not a promise that every stage will fit.
8. If several coding agents are available, assign disjoint modules only after agreeing on interfaces. A suitable split is features, deterministic ledger/rules, compiler, and integration/infrastructure. The coordinator owns shared contracts, integration and testing. The registered human team's size must independently comply with contest rules.

## Acceptance

- The source manifest passes verification. All nine score dimensions, 15 event types, 49 features, eight built-ins and ten operators are accounted for.
- `APP_ROOT`, repository creation time, current time, interfaces, the free-only budget and actual blockers are recorded without secrets.
- No application, deployment or test success is claimed before it has been observed.

## Next

Execute prompt 01. Feature, ledger and compiler development may later proceed in parallel once shared contracts and foundational storage/validation are stable.

## Evidence, failure handling and continuation

Run the concrete commands from `APP_ROOT` after creating the named deliverables. Substitute only documented paths, and never fabricate command output. Record the command, actual result, environment, commit and evidence paths in `evidence/test-ledger.jsonl` and `docs/handoff.md`. Fix failing tests and rerun directly affected cases. Do not rewrite official expected answers to match a bug.

A missing external credential blocks only the dependent live check; complete independent local work first. Commit only before the official deadline, then continue to the next main prompt without another routine confirmation. Follow `AGENTS.md` and its submission-freeze rule.
