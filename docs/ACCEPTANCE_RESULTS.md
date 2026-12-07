# Acceptance Results

Run date: 2026-12-07, development machine (Windows, i3-1215U, no GPU), db container on 127.0.0.1:55432.

| Suite | Command | Result |
|---|---|---|
| Backend: data, KPI, API, RBAC, SQL guard, RAG, graph, Copilot API | `cd backend; .\.venv\Scripts\python -m pytest -q` | **463 passed**, 0 failed |
| Dataset validator | `python scripts/validate_demo_data.py` | **PASS** |
| Frontend unit (format, filters, SSE parser) | `npm run test -- --run` | **13 passed** |
| Frontend typecheck / lint / build | `npm run typecheck`, `npm run lint`, `npm run build` | clean / 0 problems / success |
| Browser E2E (Playwright, Chromium, real API + DB + real model) | `npx playwright test` | **9 passed** (3.9 min with the live model) |
| Live LLM (Ollama qwen2.5:3b, bge-m3) | `scripts/live_copilot_check.ps1` | **RUN**: 5/5 answered, 0 invalid citations; 38–127 s per answer (above the 60 s target) |
| One-click launcher | `Start-Copilot.bat` | **RUN**: starts Docker DB, Ollama, API, web; exits cleanly |
| Docker image build / clean `compose up` | `docker compose build` | **NOT RUN**: Docker Hub unreachable |
| Load / p95 performance | — | **NOT RUN** |

## By acceptance ID (`docs/ACCEPTANCE_TESTS.md`)

Status: **PASS** = automated test executed and passing; **PASS (constraint)** = enforced by DB constraints plus the validator; **NOT RUN** = not executed.

| Area | IDs | Status | Where |
|---|---|---|---|
| Data pipeline | DATA-001, 005, 006, 007 | PASS | `backend/tests/data/test_dataset_pipeline.py` |
| | DATA-002, 003, 004 | PASS (constraint) | FK/CHECK constraints in `002_ops_tables.sql`, validator |
| KPI | KPI-001…007 | PASS | `backend/tests/data/test_kpi_*.py` (fixtures with exact numerators/denominators) |
| | KPI-008 | PASS | `backend/tests/api/test_kpi_parity.py` (overview = logistics = report) |
| | KPI-009 | PASS | E2E `dashboard.spec.ts`: drilldown keeps `region` and adds `late_only` |
| | KPI-010 | PASS | `test_graph.py` (LLM down → `/overview` 200); E2E ran with no LLM available |
| Text-to-SQL | SQL-001…008 | PASS | `backend/tests/ai/test_sql_guard.py`, `test_sql_tool.py` |
| | SQL-009 | PASS | `test_graph.py` (clarification with active period) |
| RAG | RAG-001…006 | PASS | `backend/tests/ai/test_rag.py`, `test_knowledge_index.py`, `test_graph.py` (fake embedder; lexical path also live) |
| Agent | AGENT-001…008 | PASS (fake LLM) | `backend/tests/ai/test_graph.py` |
| Approval / RBAC | APP-001…005 | PASS | `backend/tests/api/test_recommendations.py`, `test_auth_rbac.py` |
| | APP-006 | PASS | E2E `workflows.spec.ts` asserts the "tidak ada tindakan ke sistem eksternal" copy |
| Reports | REP-001…004 | PASS | `backend/tests/api/test_reports.py`; E2E Markdown export contains the disclaimer |
| Frontend E2E §9 | navigation, filter persistence/reset, drilldown, Copilot evidence/SQL/citations, viewer restrictions, mobile 390 px | PASS | `apps/web/e2e/*.spec.ts` |
| Security §9 | SQL writes/multi-statement rejected; viewer 403; injection SOP ignored; no secrets in audit; LLM outage | PASS | tests above |
| | HTML/script in model output rendered safely | PASS (by construction) | React text rendering, no `dangerouslySetInnerHTML` (lint rule `react/no-danger`) |

## Live behaviour with the real model (qwen2.5:3b + bge-m3, CPU only)

| Question | Intent | Status | Time | Evidence |
|---|---|---|---|---|
| "Berapa OTIF dan fill rate periode ini?" | kpi_lookup | completed | 38 s | 7 facts with SQL evidence |
| "Bagaimana aturan menghitung stock cover…" | sop_qa | completed | 85 s | 3 SOP references, 5 citations |
| "SKU mana yang paling berisiko stockout…" | kpi_lookup | completed | 127 s | 13 facts, 2 hypotheses |
| "Mengapa shipment terlambat meningkat…" | hybrid_rca | completed | 99 s | 7 facts, 3 hypotheses, 3 SOP references |
| "Berapa nilai kerugian finansial aktual…" | unsupported | abstained | <1 s | none (correct abstention) |

All cited evidence and citation ids existed in the returned evidence. These are single requests, not a benchmark. Summary wording quality is limited by the 3B model; see `docs/KNOWN_LIMITATIONS.md`.
