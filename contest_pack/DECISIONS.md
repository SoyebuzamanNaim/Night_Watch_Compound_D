# Decisions and scope

Decision record date: 2026-12-10, Asia/Dhaka.

## User-approved

- Python/FastAPI stack with Supabase PostgreSQL.
- Render FREE; do not switch to paid hosting or provision paid services without explicit later authorization.
- Gemini primary and automatic Groq fallback for natural-language rule compilation.
- External service for uptime monitoring.
- Add Redis only if it actually improves this workload.
- Produce a step-by-step implementation prompt ZIP after these choices were confirmed.

## Engineering defaults

- One Render instance and one Uvicorn worker initially; app.main:app.
- Plain pinned requirements.txt for deployment consistency. Pin and test the Python runtime and dependencies during implementation; do not install unbounded latest versions in the final build.
- Async PostgreSQL access, small pool, Session pooler 5432 with TLS. Copy the actual connection string, never fabricate the pooler hostname.
- Correctness engine is deterministic. Incoming event text/memo/name is data; it never instructs the compiler or server.
- One dispatcher per session, short enqueue synchronization, event application and response commit atomic in Postgres.
- Authoritative ledger/history/response replay lives in PostgreSQL. RAM is reconstructable cache only.
- UptimeRobot FREE Keyword monitor, 5-minute GET /health, keyword ok. Account setup and observed monitor checks are deployment gates, not presumed done.
- Redis disabled initially. See deployment/REDIS_DECISION.md for evidence needed to enable it.
- Current model candidates and actual provider API modes are documented in spec/COMPILER_PROVIDER_CONTRACT.md. Model availability and quality/latency remain runtime gates.
- Provisional semantics are isolated in spec/ASSUMPTIONS.md and must never be described as organizer-confirmed.

## Explicit scope

Build the two required public endpoints, all specified state and semantics, full conformance tests, recovery, repeatable deployment, evidence, documentation and submission materials. Extra dashboard, user authentication product, vector database, RAG, and general fraud heuristics are outside this preliminary scope.

## Authorization boundary

The user has approved the listed free-stack implementation plan. Routine reversible edits, test runs, commits within the contest window and deployment preparation should continue without repeated confirmation. Use authorized account access when it exists. Credentials, a missing resource identifier, a new paid charge, or an irreversible destructive operation require a specific handoff; never invent access, bypass a control, or report a deployment that was not observed. Do not communicate with organizers or other people without explicit permission.
