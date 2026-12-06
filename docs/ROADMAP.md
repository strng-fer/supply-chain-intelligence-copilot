# Product & Engineering Roadmap

Roadmap ini adalah urutan implementasi, bukan estimasi waktu. Jadwal dan kapasitas tim harus ditentukan setelah discovery.

## Phase 0 — Specification lock

**Outcome:** semua keputusan penting terkonfirmasi user.

- Jalankan discovery questionnaire.
- Inspeksi repo/runtime read-only.
- Buat Specification Register dan Decision Log.
- Konfirmasi MVP, stack, model, data size, KPI, deployment, dan acceptance.
- User menyetujui Specification Baseline.

**Exit gate:** `SPECIFICATION_LOCKED = true`.

## Phase 1 — Contracts & architecture

**Outcome:** modul dapat dikerjakan terpisah tanpa kontrak berubah-ubah.

- Finalize repository structure.
- Finalize relational schema and migrations.
- Finalize KPI formulas and analytics views.
- Finalize API schemas, error model, pagination, streaming events.
- Finalize agent graph state and tool interfaces.
- Finalize UI routes, global filter context, design tokens.
- Freeze interfaces and ownership.

**Exit gate:** architecture review approved by orchestrator.

## Phase 2 — Data & application foundations

**Outcome:** dashboard app can run against reliable synthetic data.

- Generate and validate synthetic CSVs.
- Load seed data into PostgreSQL.
- Build tested KPI views/services.
- Create FastAPI base, auth/RBAC, health checks.
- Create Next.js shell, shared filters, navigation, component system.

**Exit gate:** Overview and core domain APIs use DB-backed data.

## Phase 3 — AI capabilities

**Outcome:** copilots answer bounded, evidence-backed questions.

- Index demo SOP Markdown.
- Build authorized RAG retrieval and citation rendering.
- Implement safe Text-to-SQL and query audit.
- Implement intent routing and bounded LangGraph flow.
- Add hybrid analysis/RCA and abstention behavior.
- Create evaluation dataset and regression tests.

**Exit gate:** KPI-only, SOP-only, and hybrid questions pass evaluation.

## Phase 4 — Business workflows

**Outcome:** core user journeys complete.

- Inventory risk page and drilldown.
- Logistics shipment timeline and delay analysis.
- Procurement and supplier scorecard.
- Weekly reports and exports.
- Recommendation draft and approval simulation.
- Audit log and role-gated admin pages.

**Exit gate:** all core user journeys pass E2E tests.

## Phase 5 — Hardening & handover

**Outcome:** clean local setup and production-like documentation.

- SQL/RAG prompt-injection test suite.
- RBAC, validation, error handling, and audit review.
- Performance profiling against agreed dataset scale.
- Docker Compose clean start and data regeneration.
- Backup/restore and deployment notes if requested.
- User guide, architecture diagram, demo script, known limitations.

**Exit gate:** Acceptance Tests pass; known gaps explicitly documented.

## Future extensions (only after approval)

- ERP/WMS/TMS read-only connectors.
- PDF/DOCX/XLSX document ingestion.
- Forecast model and model monitoring.
- Scenario analysis and inventory redistribution.
- Notification integrations.
- Multi-tenant SaaS, SSO, and enterprise audit pipeline.
- Limited write-back actions with separate approval and idempotency controls.
