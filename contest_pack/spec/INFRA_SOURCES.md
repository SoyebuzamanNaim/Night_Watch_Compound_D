# Infrastructure sources

Checked **2026-12-10**. These are official provider sources, not contest-rule replacements. The approved architecture is Render Free + Supabase + UptimeRobot Free, Gemini primary/Groq fallback, and Redis only if measured evidence supports it. No infrastructure has been created merely by including this document.

## Render

| ID | Source | Use in this pack |
| --- | --- | --- |
| R1 | https://render.com/docs/free | Free limitations, shared monthly allowance, restarts, external-traffic limits |
| R2 | https://render.com/articles/do-render-apps-sleep-or-have-cold-starts | Idle wake behaviour and effect of incoming monitoring requests |
| R3 | https://render.com/docs/regions | Available regions; select appropriate region at creation |
| R4 | https://render.com/docs/blueprint-spec | `plan`, `autoDeployTrigger`, health path; pre-deploy availability |
| R5 | https://render.com/docs/web-services | Public HTTPS web service and port binding |
| R6 | https://render.com/docs/configure-environment-variables | Environment secrets and runtime secret-file paths |
| R7 | https://render.com/docs/deploys | Specific commits and automatic-deployment behaviour |
| R8 | https://render.com/docs/key-value | Cache persistence and restart limitations |
| R9 | https://render.com/docs/compute-plans | Current Free cache/service capacities and plan identifiers |
| R10 | https://render.com/acceptable-use | Respect access and usage restrictions; no limit circumvention |

## Supabase

| ID | Source | Use in this pack |
| --- | --- | --- |
| S1 | https://supabase.com/docs/guides/database/connecting-to-postgres | Actual pooler URL, session/transaction modes, IPv4, prepared statements |
| S2 | https://supabase.com/kb/troubleshooting/supabase--your-network-ipv4-and-ipv6-compatibility-cHe3BP | Hosting network compatibility |
| S3 | https://supabase.com/docs/guides/platform/ssl-enforcement | TLS verification and project CA |
| S4 | https://supabase.com/docs/guides/platform/regions | Project regions |
| S5 | https://supabase.com/pricing | Current plan limits; no automatic upgrade is assumed |

## External monitoring and optional cache

| ID | Source | Use in this pack |
| --- | --- | --- |
| U1 | https://uptimerobot.com/free-uptime-monitoring/ | Free allowance and five-minute checks |
| U2 | https://uptimerobot.com/knowledge-hub/monitoring/what-is-http-monitoring/ | HEAD default; paid manual GET; Keyword GET on Free |
| U3 | https://uptimerobot.com/terms-fair-use/ | Normal monitor use; no coordinated accounts to evade limits |
| U4 | https://help.uptimerobot.com/en/articles/11358364-how-to-create-your-first-monitor-on-uptimerobot-quick-setup-guide | Monitor creation workflow |
| C1 | https://upstash.com/docs/redis/features/restapi | Optional remote cache transport; temporary database expiry caveat |
| F1 | https://fastapi.tiangolo.com/deployment/concepts/ | Async concurrency and worker process memory separation |

## Contest documents

- `sources/Night_Watch_Problem_Statement.pdf`, pp. 6-7: timing and HTTP readiness/response limits; p. 15: reliability and submission.
- `sources/Byte-City-Rulebook.pdf`, pp. 5-6: hosted API, deployed commit, unchanged service through finalist announcement, repository/AI-tool requirements.
- `sources/Night_Watch_Rule_Language.pdf`, p. 9: compilation time counts toward the request deadline; explicit compilation-failure behaviour.

Provider facts were checked on the date above and may change. Before provisioning, verify the actual account settings and current plan. Performance recommendations in this pack are engineering proposals that require measurement; source documentation is not evidence that this particular application passed its tests.
