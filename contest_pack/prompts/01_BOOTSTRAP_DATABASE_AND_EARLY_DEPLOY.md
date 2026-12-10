# Prompt 01 — Start the service, database and first real endpoint

## Inputs and prerequisite

Use the interfaces established in prompt 00, `deployment/RENDER_SUPABASE_UPTIME.md` and `deployment/.env.example`. This step is an early connectivity checkpoint, not a completed competition submission.

## Deliverables

1. Create a minimal installable Python application with `app/main.py`, strict settings loading, application lifespan management, secret-redacting logs, pinned `requirements.txt` and `requirements-dev.txt`, and a pin for the selected Python runtime. Include `.gitignore` entries for `.env`, provider secrets, local certificates, caches and build artifacts.
2. Implement `GET /health` with the exact specified response once startup requirements are ready. Health checks must not call Gemini/Groq or mutate bank state. Add an actual health endpoint test. Scaffold `POST /decide` without fabricating valid competition outcomes; clearly identify unfinished behavior until integration is complete.
3. Implement an asynchronous database connection pool lifecycle and migration/version tooling. Use a fresh application schema separated from unrelated existing data. Do not DROP, TRUNCATE or reset an existing project. Make migrations reproducible and safe to rerun under version tracking.
4. Prepare `render.yaml` for the free plan, one Python web service, `healthCheckPath: /health`, manual deployments with `autoDeployTrigger: off`, and `app.main:app` running with one worker. Do not use a paid `preDeployCommand`; run migrations explicitly through authorized tooling before startup. Use the actual Supabase pooler URL and verified TLS rather than inventing a hostname.
5. When authorized access is available, deploy this bootstrap to Render and observe its real HTTPS health response, plan and deployed commit SHA. Configure the external monitor when the health URL is available; prompt 10 performs its full verification. If access is unavailable, finish the tested configuration files, record the exact handoff needed and continue independent core implementation.
6. Label this release `BOOTSTRAP_ONLY`. Do not submit it or describe `/decide` as complete.

## Commands and acceptance gates

Create `tests/test_health.py`, then run:

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q tests/test_health.py
python -m compileall -q app
```

Use the project's implemented migration and connection-check commands against a disposable/local database first, then against the intended authorized project. Record actual output and the schema version. A passing live health check proves connectivity, not full decision correctness. Never print passwords, connection strings containing secrets or provider keys in the report.

## Next

Continue to prompt 02.

## Evidence, failure handling and continuation

Run the concrete commands from `APP_ROOT` after creating the named deliverables. Substitute only documented paths, and never fabricate command output. Record the command, actual result, environment, commit and evidence paths in `evidence/test-ledger.jsonl` and `docs/handoff.md`. Fix failing tests and rerun directly affected cases. Do not rewrite official expected answers to match a bug.

A missing external credential blocks only the dependent live check; complete independent local work first. Commit only before the official deadline, then continue to the next main prompt without another routine confirmation. Follow `AGENTS.md` and its submission-freeze rule.
