# Implementation Plan

Baseline: `SPECIFICATION_BASELINE.md` (locked). Contracts: `docs/CONTRACTS.md` (frozen).
Execution: serial subagents with exclusive file ownership (H3). Orchestrator reviews diffs and runs tests after each module.

| Module | Owner | Owns (files) | Depends on | Definition of Done |
|---|---|---|---|---|
| M1 Contracts | Orchestrator | `docs/CONTRACTS.md`, baseline docs | M0 | Frozen, logged |
| M2 Data + DB | Data Engineer | `backend/sql/**`, `backend/app/db/**`, `scripts/validate_demo_data.py`, `data/test_fixtures/kpi_*`, `docker-compose.yml` (db service) | M1 | Migrations apply on clean DB; seed loads 13 tables with counts equal to metadata.json; KPI view tests on fixtures pass (KPI-001..007, DATA-001..007) |
| M3 Backend API | Backend Engineer | `backend/app/{core,api,schemas,analytics,domain,approvals,reports}/**`, `backend/tests/api/**`, `docs/openapi.json` | M2 | All non-Copilot endpoints in CONTRACTS §6; RBAC tests (APP-001..006); report export (REP-001..004); OpenAPI exported |
| M4+M6 AI | AI Engineer | `backend/app/ai/**`, `backend/app/knowledge/**`, `backend/app/api/v1/copilot.py`, `backend/tests/ai/**`, `data/test_fixtures/sop_injection_test.md` | M2, M3 | SQL guard tests SQL-001..009; RAG tests RAG-001..006; graph tests AGENT-001..008 with fake LLM; works with Ollama when present |
| M5+M7 Frontend | Frontend Engineer | `apps/web/**` | M3 (openapi) | All pages in PRODUCT_DESIGN §2; filters persist; states handled; Playwright smoke |
| M8 QA | QA Engineer | `backend/tests/acceptance/**`, `apps/web/e2e/**`, `docs/ACCEPTANCE_RESULTS.md` | M2–M7 | Acceptance results recorded honestly |
| M9 Deploy + docs | DevOps + Docs | `docker-compose.yml` (api/web/ollama), Dockerfiles, `README.md`, `docs/SETUP.md`, `docs/KNOWN_LIMITATIONS.md` | M8 | Clean `docker compose up` verified; setup + demo script |

## Integration checkpoints

A baseline approved ✔ · B contracts frozen ✔ · C data + API + shell · D dashboard on live DB · E Copilot with real evidence · F reports/approvals UI→API · G security + E2E · H clean setup.

## Risks

- Local 3B model on CPU: slow, weaker reasoning → deterministic router + KPI templates, LLM only for synthesis; fake LLM in tests.
- Docker Desktop VM 8 GB: Ollama + Postgres + web fit, but model pull is slow.
- Single checkout: modules run serially to avoid file conflicts.
