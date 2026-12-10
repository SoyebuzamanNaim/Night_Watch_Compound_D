# Skills and tools: use real capabilities

The pack was prepared using PDF reading/extraction and independent specification/deployment/provider reviews. It contains instructions for the implementation agent, not a claim that all runtime accounts or coding skills are installed.

## On the coding machine

1. Inventory available skills/tools using that environment's advertised discovery mechanism.
2. Read relevant instructions before applying a skill: repository/code work, Python/backend implementation, PostgreSQL migrations, testing, Render deployment, secret configuration and browser verification when needed.
3. Use official provider SDK/API docs for Gemini and Groq. Do not substitute an old tutorial's model name or API shape.
4. Prefer an authorized connector/API/CLI for deployment. Use an authorized browser session for settings/monitor creation only if appropriate capabilities exist. If login/payment/secret input requires the user, prepare the exact configuration first and hand off that one step.
5. PDF skills apply to reading the supplied source documents; frontend-design and image-generation skills do not improve the graded API and are not prerequisites.
6. A missing optional skill is not a fatal dependency. Use documented tools and actual tests when equivalent capability is available; state limitations honestly.

## Suggested implementation toolchain

Python, FastAPI, Uvicorn, a strict validation layer, async PostgreSQL driver, provider SDKs or bounded async HTTP clients, pytest with async support, property-based testing where useful, a linter, Git, and provider tooling for authorized deployment. Pin actual tested versions. Follow the provider contract for the current model/API pairing. Avoid redis/vector/queue services that are not justified by measured needs.

## Safety and permissions

The user's approved free deployment scope carries forward. Routine edits/test fixes do not need repeated confirmation. New charges, destructive deletion of existing data/resources, or messages to others need specific authorization. Never modify permissions or instructions to circumvent a failed approval. If an action is blocked by a capability or rule, explain its actual source and offer the prepared concrete next step.
