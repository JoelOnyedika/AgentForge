# Progress against the product spec

Percentages are a judgement, not a measurement. "Done" means built and covered by tests with faked providers, not proven in production.

| Phase | About | Main things missing |
|---|---|---|
| 0 Foundation | 70% | pgvector, decision records, Compose never run, worker not in Compose |
| 1 Identity and tenancy | 85% | Real Supabase test, two-factor sign-in |
| 2 Agents | 90% | Restore an old version, unarchive |
| 3 Runtime | 70% | Run event timeline, automatic resume after a crash, real provider tests |
| 4 Tools and MCP | 75% | MCP OAuth, redaction of tool results |
| 5 Knowledge | 70% | pgvector, separate knowledge bases, background ingestion |
| 6 Publishing | 75% | Finer key scopes, fuller usage page |
| 7 Evaluations | 70% | Background runs, comparing versions |
| 8 Hardening | 40% | Deployment never run, monitoring, independent security review |

The spec's frontend stack has not been used: the web app is plain HTML, CSS and JavaScript.
