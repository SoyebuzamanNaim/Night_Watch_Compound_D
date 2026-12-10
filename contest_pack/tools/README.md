# Included verification tools

These tools test the prompt pack and help test a future application. They are not a Night Watch implementation.

## Install

Use Python 3.11 or newer. This pack's tools were tested on Python 3.12.16 with HTTPX 0.28.1.

    python -m pip install -r tools/requirements.txt

The application chooses and pins its own supported runtime and dependencies during prompt 00. Keep its HTTPX dependency compatible with any imported helper or run these tools in their own environment.

## Validate the pack

From the extracted pack root:

    python tools/validate_pack.py

This checks original-source hashes, ordered prompts, feature/keyword coverage, environment placeholders, reference vectors, helper syntax, and replay-client tests. It writes evidence/PACK_VALIDATION.json and the replay-tool test log.

The vector check uses a small independent reference calculation to detect mistakes in the hand-curated vectors. It does not execute a future application's interpreter. The implementation agent must run those same cases against its actual engine.

## Replay the official fixture against an application

    python tools/replay_night.py --base-url http://127.0.0.1:8000 --fixture sources/Night_Watch_Night_0.json --report local-replay.json

For the real deployed API, replace the base URL with its actual HTTPS URL and add --commit with the verified deployed SHA. Never invent the URL or SHA.

The client:

- Sends the out-of-order block in its declared [4, 3] submission order without waiting for 4 before submitting 3.
- Reuses one asynchronous HTTP client and applies a total response deadline, not merely a per-socket idle timeout.
- Requires health readiness within the configured positive finite window, by default 90 seconds.
- Generates fresh session IDs by default and never edits the fixture file.
- Checks expected HTTP status, error codes, graded fields, JSON types and ordered arrays.
- Accepts only the documented optional forms and does not demand identical explanation prose.
- Requires explanation presence and flags its meaning for manual review.
- Reports all differences and measured request times, with a nonzero exit code on failure.

The recorded dispatch order is the client's submission order. Confirm remote buffering with application logs or targeted integration evidence; network arrival order can differ.

Use --preserve-session-ids only when deliberately replaying the same isolated application session to test idempotency. Do not reset a database to make a repeat test pass. The runner is not a full load generator, an adaptive hidden grader, or an uptime guarantee. Prompt 09 creates the separate application workload benchmark.

## Test the client itself

    python -m unittest discover -s tools -p 'test_replay_tool.py' -v

The loopback HTTP stubs in the tests return controlled fixture/error data solely to verify client dispatch, comparison and deadlines. They bind to localhost during the tests and must never be deployed or submitted as the application.

## Sources

- HTTPX async client lifecycle: https://www.python-httpx.org/async/
- Python asynchronous deadlines: https://docs.python.org/3/library/asyncio-task.html
- Grading and timing: sources/Night_Watch_Problem_Statement.pdf, sections 5, 6, 8, 12 and 14.

Checked during preparation on 2026-12-10.
