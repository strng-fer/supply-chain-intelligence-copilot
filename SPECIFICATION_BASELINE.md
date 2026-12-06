# Specification Baseline

Status: APPROVED  
Specification locked: `true`  
Approved by user: yes ("setujui semua default", then "yes" to the approval question)  
Approval date: 2026-12-06

## 1. Confirmed product goals

- Primary user: Supply Chain Manager. Logistics, Inventory, Procurement and Analyst personas are also supported.
- Top 3 MVP problems: 7-day stockout risk, late shipments, supplier performance.
- One app combining KPI dashboards, SQL-backed analytics, SOP retrieval (RAG), evidence-backed RCA, weekly reports and a simulated approval workflow.

## 2. Users, roles, and journeys

| Role | Permissions |
|---|---|
| VIEWER | Read dashboards and domain pages |
| ANALYST | VIEWER + Copilot, SQL analytics, reports, create/submit recommendation drafts |
| MANAGER | ANALYST + approve / reject / request revision, view audit log |
| ADMIN | MANAGER + users, knowledge sources, system health |

Seeded demo accounts with documented demo-only credentials; disabled unless `APP_ENV=development`. Roles enforced in the backend.
Journeys A–D from `docs/PRD.md` §6.

## 3. MVP scope and exclusions

In scope: Overview, Inventory, Logistics, Procurement/Supplier, AI Copilot, Reports, Approvals, Admin; global filters (date range, region, warehouse, category); drilldowns; weekly report with Markdown/CSV export; simulated approval with audit trail.

Out of scope: live ERP/WMS/TMS or any external integration; any real procurement/inventory/shipment/messaging action; document upload; PDF/Excel export; what-if scenarios; forecasting models; multi-tenant; SSO; TLS/backups/monitoring; cloud deployment; presenting synthetic data as real performance.

## 4. Technology and runtime decisions

| Area | Approved decision | Reason / constraint |
|---|---|---|
| Frontend | Next.js + TypeScript, Tailwind + shadcn-style components, Recharts | Proposed baseline |
| Backend | FastAPI + Pydantic, SQLAlchemy, Python 3.12 | Host has Python 3.12.10 |
| Database/vector | PostgreSQL + pgvector (Docker); schemas `ops`, `analytics`, `knowledge`, `app`, `audit`; read-only role for AI SQL, app role for writes | Least privilege |
| Agent orchestration | LangGraph, typed state, max 10 steps / 6 tool calls | Bounded workflow |
| LLM runtime/model | Ollama, default `qwen2.5:3b`; optional OpenAI-compatible provider, off by default | No GPU, 16 GB RAM |
| Embedding model | `bge-m3` via Ollama | Multilingual |
| Queue | None; synchronous + SSE streaming | MVP simplicity |
| Container/deployment | Docker Compose, local laptop only | |

## 5. Synthetic data

- Scale: medium (bundled dataset kept unchanged). `as_of_date`: 2026-12-06, seed 42.
- Warehouses/regions: Jakarta, Bandung, Semarang, Surabaya, Bandar Lampung, Medan, Makassar.
- Product categories: beverages, instant food, cooking ingredients, dairy, personal care, household.
- History/forecast: 30 days snapshots / 14 days forecast.
- Edge cases missing from data (e.g. cancelled shipments) covered by test fixtures.
- Generated CSVs committed to git. Validator extended for forecast-after-as_of and received ≤ ordered.

## 6. KPI definitions

As written in `docs/DATA_DICTIONARY.md` §5, computed only in SQL views / backend code:

- OTIF, fill rate, supplier OTD / in-full, stock cover (N/A on zero demand), projected available stock 7d and stockout risk, inventory value, shipment delay rate, lead-time variance.
- Supplier score bands: thresholds documented in `docs/CONTRACTS.md` (see DEC-004).

## 7. AI behavior and tool permissions

- Intents: KPI lookup, trend, SOP Q&A, hybrid RCA, report. No hypothetical scenarios.
- Simple KPI questions use deterministic code; graph is used for hybrid/RCA/report.
- SQL: KPI templates first; fallback single validated SELECT over allowlisted `analytics` views; bound parameters; 200-row limit; 5 s timeout; audited. SQL preview visible, collapsed by default.
- RAG: seeded Markdown SOPs only. Citation format `[title § section]` with snippet; only retrieved chunks may be cited.
- Prompt-injection test SOP added outside the normal demo sources.
- Responses separate facts, hypotheses, recommendations, limitations; abstain when evidence is insufficient.
- Recommendation types: reorder suggestion, supplier escalation, delivery investigation; drafts only after explicit user action.

## 8. UI and export

- Screens: per `docs/PRODUCT_DESIGN.md` §2. Language: Bahasa Indonesia, technical terms in English.
- Desktop-first, responsive; design tokens per PRODUCT_DESIGN §9; synthetic-data label always visible.
- Export: Markdown and CSV.

## 9. Security and operations

- Auth/RBAC: seeded users, signed session token, server-side role checks.
- Deployment: local laptop, Docker Compose.
- Performance: dashboard p95 < 3 s; analytics query p95 < 2 s; AI answer p95 < 60 s on CPU.
- Dashboard must keep working when the LLM is unavailable.
- Backup/observability: structured logs + audit tables only.

## 10. Acceptance criteria

`docs/ACCEPTANCE_TESTS.md`, core paths automated with pytest and Playwright. Tests not run are reported as `NOT RUN`.

## 11. Open items and risks

- AI quality/latency limited by a 3B model on CPU; optional external provider mitigates.
- Docker Desktop must be running.
- No material open items.

## 12. Approval

User approval statement: "yes" in reply to "Apakah Specification Baseline ini sudah benar dan boleh saya jadikan acuan implementasi?"  
Approval date/context: 2026-12-06, Kiro chat session.
