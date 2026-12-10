# Prompt 07 - Integrate the HTTP contract and replay Night 0

## Prerequisites

Complete the implementations and local component tests from Prompts 02-06. The pack's `tools/replay_night.py` is a transport and field-comparison helper. It does not provide expected answers for every possible hidden scenario.

## Work

1. Wire `POST /decide` to strict validation, the session dispatcher, compilation only for rule-bearing events, deterministic transitions, and durable responses. Return the stored result synchronously. Match the specified HTTP status and error body; do not leak a framework exception trace or substitute the framework's validation schema.
2. Non-money events return ACK. Money-in events bypass the rule engine and credit the account. Money-out pipeline order, facts, balance, and explanation follow the specification. Error responses must not contain fictitious money outcomes.
3. Start the local service with one worker and a disposable or explicitly isolated test database/session namespace. Replay the original, unmodified fixture with the bundled runner. Confirm that `[4, 3]` is sent concurrently; never wait for event 4's response before sending event 3.
4. Compare graded fields, HTTP status, strict JSON value types, and ordered arrays. Accept the specification's optional forms: non-money `balance_after` may be omitted or null; responses that bypass the rule engine may omit `facts` or use `{}`; facts for names outside the keyword table may be absent or null. Unlisted response fields are ignored by the contract. Every money event still requires a human-readable, faithful `explanation` string; its prose need not equal the reference explanation. Review the expected event 6 result - HOLD, available balance 65000, and four facts - as a sanity check. Never hard-code those answers in production.
5. Replay another run with fresh session IDs. Then use application tests to resend the exact original session events and verify that duplicates return identical stored responses across rule changes. The default helper creates a new session namespace to keep separate replay runs isolated.
6. Add HTTP-level tests for all 15 event types and every specified error. Test malformed JSON and valid JSON that is not an object at the HTTP wire level.

## Commands

Create `tests/test_api_contract.py` and run it. From `PACK_ROOT`, with the local server running:

    python tools/replay_night.py --base-url http://127.0.0.1:8000 --fixture sources/Night_Watch_Night_0.json --report /ABS/APP_ROOT/evidence/night0-local.json

Use the actual absolute `APP_ROOT` path. Inspect both the exit code and the report. The fixture covers only one short night; passing it does not replace Prompt 08. If provider credentials are absent, a deterministic test compiler may be injected only into clearly labeled, isolated tests. The final deployed service must use the approved real compiler.

## Next

Continue to Prompt 08.

## Evidence, failure handling and continuation

Run the concrete commands from `APP_ROOT` after creating the named deliverables, except for the replay command explicitly run from `PACK_ROOT` above. Substitute only documented paths; never fabricate outputs. Record the actual command, result, environment, commit, and evidence paths in `evidence/test-ledger.jsonl` and `docs/handoff.md`. Fix failed tests and rerun the directly affected cases. Do not rewrite official expected answers to match a bug. A missing external credential blocks only the dependent live check; finish all independent local work first. Commit only before the official deadline, then continue to the next main prompt without another routine confirmation. Follow `AGENTS.md` and its freeze rule.
