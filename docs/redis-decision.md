# Redis decision

The original approved design keeps Redis off until an identical-workload A/B benchmark demonstrates useful end-to-end improvement. The user's later instruction explicitly requested creation of an Upstash database and a JavaScript SDK client. That authorizes free resource preparation, while the Python banking pipeline remains `ENABLE_REDIS=false`.

`@upstash/redis` 1.41.1 is pinned. `lib/redis.ts` reads environment credentials, disables automatic retries and bounds requests to 1000 ms. It is separate from the Python runtime. No rate limiter or alternate financial store was added.

The Codex Upstash plugin and named SDK skill were installed; OAuth authentication succeeded. The actual Free database `night-watch-compound-d` is active in `ap-southeast-1` (Singapore), with no read replicas or automatic upgrades. MCP PING returned PONG. REST credentials were transferred directly into ignored mode0600 env files without printing. See `evidence/upstash-provisioning.json` and the SDK ping test ledger. The initial300ms SDK ping timed out; the optional standalone client now allows1000ms.

No Redis improvement benchmark has run, and there is no measured reason to enable it. Provider cold-call latency, translation quality and quota limits are not fixed by adding a Redis hop. PostgreSQL remains authoritative for all bank state and exact replay. Do not use an unclaimed 72-hour temporary database for a service that must remain available through 14 December.
