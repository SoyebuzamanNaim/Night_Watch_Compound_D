# Package contents and verification

This is an implementation prompt pack for the approved Render Free / Supabase / Gemini-to-Groq design. It is not a completed hosted application.

## Start

Read START_HERE_BN.md, then use the master execution instructions in RUN_ALL_PROMPTS.md with your coding agent. The main prompts run from 00 through 11; prompt 12 is for resuming or triaging an interrupted run. Paths are explained in AGENTS.md.

## Prompt map

| Prompt | Outcome |
| --- | --- |
|00| Verify sources, time, access and module contracts |
|01| Bootstrap API/database and early real health deployment |
|02| Exact validation and durable identity/state |
|03| Implement all 49 features and 8 built-in facts |
|04| Deterministic rules, ledger, holds, verdicts and freezes |
|05| Gemini primary/Groq fallback compiler |
|06| Ordered dispatcher, gaps, duplicate replay and recovery |
|07| HTTP integration and official Night 0 replay |
|08| Full conformance and adversarial application tests |
|09| Provider failover, actual latency and Redis decision |
|10| Render Free deployment, UptimeRobot monitor and hosted verification |
|11| Final release identity, video/submission material and freeze |
|12| Resume/triage without losing state or violating cutoff |

## Supporting material

- Four unmodified original competition files and their SHA256 manifest.
- API/semantics/architecture/assumptions documents with source references.
- Machine-readable catalog: 49 features, 8 built-ins, 36 explicit event-field names.
- Curated test data: 66 operator leaf vectors and 8 condition-tree vectors.
- Broader scenario and compiler failure/translation test plans.
- Current provider and infrastructure documentation sources, checked 10 December 2026.
- Free deployment/uptime instructions and secret-free environment template.
- Runnable replay client, 30 client/transport self-tests, and a pack validator.

## Verified during pack creation

See evidence/PACK_VALIDATION.json and evidence/replay-tool-tests.txt. The validator checks 17 pack properties, all 74 curated vector expectations, and 30 replay-client/transport tests. The transport tests include real loopback HTTP with the [4, 3] wave, error responses, and slow-response deadlines. These are tests of the tools/reference pack, not of a completed application.

The original JSON lacks a trailing newline; it is intentionally preserved byte-for-byte. Generated text has final newlines. No usable API key or database credential is included.

## Still requires execution

See evidence/APPLICATION_STATUS.json. Real application implementation and tests, actual Gemini/Groq calls and quota checks, Supabase migrations, Render deployment, monitor creation and competition submission have not been performed by producing this pack. The prompts give the coding agent explicit gates for each and forbid reporting an unrun check as passed.

## Delivery integrity

MANIFEST.sha256 covers every packaged file except itself. The ZIP is checked for unsafe paths, missing/extra members, CRC errors and byte-for-byte agreement with the packaged files. It excludes Python bytecode caches and temporary files.
