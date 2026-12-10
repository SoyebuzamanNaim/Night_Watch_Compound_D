# Night Watch — Compound D

A FastAPI implementation of the Mission 01 banking-event API. PostgreSQL stores accepted events, session state and exact replies. Gemini compiles English rules; Groq is the bounded fallback. Every payment decision and explanation is deterministic Python.

Live API: https://night-watch-58zk.onrender.com · Health: https://night-watch-58zk.onrender.com/health

Render Free Singapore deployment is verified. See [release evidence](evidence/render-deployment.json) for the exact deployed SHA and [handoff](docs/handoff.md) for passed checks and remaining provider reliability failures.

## Run

Use Python **3.12.13**. Dependencies and transitive versions are pinned in `requirements.txt` and `requirements-dev.txt`.

```sh
uv venv --python 3.12.13
uv pip install -r requirements-dev.txt
cp .env.example .env
# Populate the ignored .env securely; never commit credentials.
.venv/bin/python scripts/with_env.py .env -- .venv/bin/python -m app.db migrate
.venv/bin/python scripts/with_env.py .env -- .venv/bin/python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1
```

The database setting must use the actual Supabase **Session pooler on port 5432**, `sslmode=verify-full`, and the downloaded CA certificate through `sslrootcert`. Migrations create the isolated `night_watch` schema and never reset existing data. Production startup requires both compiler keys. Configure secrets through the environment; the application does not implicitly load `.env`.

`GET /health` returns exactly `{"status":"ok"}` once startup and database readiness succeed. `POST /decide` accepts the competition event object and returns its synchronous result. See [the HTTP contract](contest_pack/spec/API_CONTRACT.md).

## Test

For a fresh disposable local PostgreSQL instance:

```sh
.venv/bin/python scripts/local_database.py
.venv/bin/python scripts/with_env.py .env.local -- .venv/bin/python -m app.db migrate
.venv/bin/python -m pytest -q
.venv/bin/python -m ruff check app tests scripts
.venv/bin/python -m compileall -q app
```

Actual Supabase tests require credentials in ignored `.env.secrets` and explicit authorization through `RUN_SUPABASE_TESTS=1`. Otherwise those two external integration tests are visibly skipped. They write only fresh synthetic session IDs in the application schema.

```sh
RUN_SUPABASE_TESTS=1 .venv/bin/python -m pytest -q
.venv/bin/python -m scripts.provider_smoke --help
.venv/bin/python contest_pack/tools/replay_night.py --base-url http://127.0.0.1:8000 --fixture contest_pack/sources/Night_Watch_Night_0.json --report evidence/night0.json
.venv/bin/python scripts/load_check.py --base-url http://127.0.0.1:8000 --report evidence/load-local.json
```

Application tests, pack-tool self-tests, mocked failover, real provider probes and public deployment checks are separate evidence categories. See [the evidence ledger](evidence/test-ledger.jsonl), [coverage map](docs/conformance-coverage.md) and [handoff](docs/handoff.md). Hidden tests are unavailable. Provider benchmark failures remain in the reports; passing deterministic tests does not establish model translation quality or available quota.

## Design

- All 15 event types, 49 history features, eight built-ins and ten operators are implemented.
- Each session has one asynchronous sequencer. Short database transactions never wait for a model or sequence gap.
- Atomic commits cover financial state, ordered progress, valid history and the exact response. Duplicate wire responses use canonical JSON serialization.
- Pending acceptance and gap timers survive restart. Financial plans that exhaust their ingress deadline are discarded before commit.
- Compilers produce a closed, validated AST. Models never receive runtime account balances or history and never decide a payment.
- Cache keys include exact ruleset content, schema, complete keyword registry, compiler instructions and provider/model settings.
- Unspecified aggregation/gap/extra-field policies are provisional: [assumptions](docs/assumptions.md).

The initial configured candidates are `gemini-3.5-flash-lite` and Groq `openai/gpt-oss-120b`. Actual probes, failures and any measured candidate changes are documented in [compiler evidence](docs/compiler.md). No model is changed after the release freeze.

## Deployment and freeze

`render.yaml` describes one **Render Free** Python web service, one worker, `/health` readiness and automatic deployments off. Supabase is the durable database; the verified region is Singapore. Apply migrations explicitly before startup. Do not use a paid pre-deploy job.

External monitoring must be an actual UptimeRobot Free Keyword monitor: GET `/health`, five-minute interval, keyword `"ok"`. Configuration alone is not an observed monitor check or an uptime guarantee. See [deployment instructions](contest_pack/deployment/RENDER_SUPABASE_UPTIME.md).

No code, configuration, model or schema changes after **10 December 2026, 22:00 Asia/Dhaka**. Keep the released service unchanged and available through **14 December 2026, 22:00 Asia/Dhaka**. A private event repository must be made accessible to the organizers according to the official submission rules.

## Optional Upstash client

The user separately requested `@upstash/redis`; it is pinned in `package-lock.json` and instantiated in `lib/redis.ts`. Its actual REST credentials belong in ignored `.env`. The Python decision pipeline keeps `ENABLE_REDIS=false`: no useful end-to-end improvement has been established. No public API rate limiter was added. PostgreSQL remains the sole financial and replay authority.

## Credits and disclosure

Built during the event with OpenAI Codex coding assistance (GPT-6 family; CLI assistance also used GPT-6.1-Sol), with human review required before submission. Gemini and Groq are used for rule compilation only. Every team member should be able to explain the implementation and the observed limitations.

Open-source dependencies: [FastAPI](https://github.com/fastapi/fastapi), [Starlette](https://github.com/Kludex/starlette), [Uvicorn](https://github.com/encode/uvicorn), [asyncpg](https://github.com/MagicStack/asyncpg), [HTTPX](https://github.com/encode/httpx), [jsonschema](https://github.com/python-jsonschema/jsonschema), [pytest](https://github.com/pytest-dev/pytest), [pytest-asyncio](https://github.com/pytest-dev/pytest-asyncio), [Ruff](https://github.com/astral-sh/ruff), [pgserver](https://pypi.org/project/pgserver/), and [Upstash Redis SDK](https://github.com/upstash/redis-js). Original competition attachments and pack guidance are preserved under `contest_pack/`; they are specification material, not authored application code or proof of tests passing.
