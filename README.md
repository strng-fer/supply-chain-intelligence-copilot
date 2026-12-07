# Supply Chain Intelligence Copilot

**An operations dashboard with an AI copilot for an Indonesian FMCG distributor. Every number is computed by SQL, every answer shows its evidence, and every action needs human approval.**

> ⚠️ **Demo project with 100% synthetic data.** The company *Nusantara Distribusi Pangan*, its suppliers, customers, products and transactions are fictional. Indonesian city names are used for geography only.

![Overview dashboard](docs/images/overview.png)

---

## The business problem

A distributor makes or loses money on three questions every week:

1. **Which products will run out before the next delivery arrives?**
2. **Why are deliveries late, and where?**
3. **Which suppliers are delivering late or short?**

The data exists, but it is scattered across warehouse, procurement and carrier systems. So in practice:

- **answers are slow**: an analyst joins spreadsheets before anyone can act;
- **teams disagree on the numbers**: OTIF is counted differently by logistics and sales;
- **dashboards show *what* but not *why***: root-cause analysis is manual and often skipped;
- **SOPs are not applied consistently**: the escalation rules sit in a document nobody opens.

A generic AI chatbot makes this worse: it invents numbers and cites policies that don't exist.

👉 Full problem definition, users, value hypotheses and risks: **[docs/BUSINESS_CASE.md](docs/BUSINESS_CASE.md)**

## The solution

| Capability | What the user gets |
|---|---|
| **One source of KPI truth** | OTIF, fill rate, delay rate, supplier OTD / in-full, stock cover, 7-day projected stock and inventory value are defined once in SQL views. Dashboard, report and Copilot always agree. |
| **Exception-first dashboards** | Overview, Inventory, Logistics and Procurement pages lead with what needs attention. Every KPI drills down to its records, and filters follow you across pages. |
| **Evidence-based AI Copilot** | Ask in Bahasa Indonesia. Answers separate **facts** (computed by code), **SOP references** (cited), **hypotheses** (with confidence) and **limitations**, with the SQL and rows behind them. It declines when the data can't answer. |
| **One-click weekly report** | Executive summary, KPI table with an explicit comparison period, top exceptions and follow-ups. Export to Markdown or CSV. |
| **Human-in-the-loop approvals** | Copilot suggestions become drafts → analyst submits → manager approves or rejects, with a full audit trail. **No action is ever sent to an external system.** |

## Key points

- 🔢 **The AI never produces numbers.** KPI values come from deterministic SQL; the model only phrases and connects them.
- 🔗 **Every claim is traceable.** Facts link to queries, SOP references link to retrieved sections. Citations the model invents are removed before display.
- 🧭 **Correlation ≠ causation.** Patterns are labelled as associations; a missing scan is a data gap, not proof of a cause.
- 🔒 **Safe Text-to-SQL.** A read-only database role limited to 7 views, an AST validator that rejects writes, multiple statements, system tables and unsafe functions, plus row/time limits and an audit trail.
- 🛡️ **Prompt-injection resistant.** Retrieved documents are treated as untrusted data (tested with a malicious SOP).
- 👤 **People decide.** Role-based access (Viewer, Analyst, Manager, Admin), enforced in the backend.
- 💻 **Local and private.** The LLM runs on the machine via Ollama; no data leaves it. If the model is down, dashboards and reports keep working.

## Screenshots

| AI Copilot: late-delivery RCA with SQL evidence and SOP citations | Inventory: 7-day stockout risk |
|---|---|
| ![Copilot](docs/images/copilot-rca.png) | ![Inventory](docs/images/inventory.png) |
| **Weekly report with comparison period** | **Simulated approval with audit trail** |
| ![Weekly report](docs/images/weekly-report.png) | ![Approvals](docs/images/approvals.png) |
| **Logistics: delayed shipments** | **Supplier scorecard (OTD and in-full separated)** |
| ![Logistics](docs/images/logistics.png) | ![Supplier scorecard](docs/images/supplier-scorecard.png) |

## Architecture

```mermaid
flowchart LR
  U[Browser<br/>Next.js dashboard] -->|JSON / SSE| API[FastAPI<br/>RBAC · filters · audit]
  API --> KPI[KPI & domain services]
  API --> REP[Reports & approvals]
  API --> CP[Copilot<br/>LangGraph workflow]
  CP --> T1[KPI query templates]
  CP --> T2[Guarded Text-to-SQL<br/>sqlglot validator]
  CP --> T3[RAG over SOPs<br/>hybrid vector + lexical]
  CP --> LLM[Ollama<br/>qwen2.5:3b]
  T3 --> EMB[bge-m3 embeddings]
  KPI --> V[(PostgreSQL 16 + pgvector<br/>analytics views)]
  REP --> V
  T1 --> V
  T2 -->|read-only role| V
  T3 --> V
```

### How a Copilot question is answered

```mermaid
flowchart TD
  A[Question + active filters] --> B[Validate role and filters]
  B --> C{Route intent<br/>keyword rules first}
  C -->|KPI / trend| D[Run approved KPI templates]
  C -->|SOP question| E[Retrieve SOP sections]
  C -->|Why? / RCA| D
  C -->|Why? / RCA| E
  C -->|Unsupported, e.g. financial loss| X[Abstain and explain missing data]
  C -->|Ambiguous| Y[Ask a clarifying question]
  D --> F[Facts computed by code]
  E --> F
  F --> G[LLM writes summary, hypotheses, recommendations<br/>evidence wrapped as untrusted data]
  G --> H[Check: drop unknown citations, rewrite causal claims,<br/>flag conflicting SOPs, redact secrets]
  H --> I[Answer with evidence panel]
```

Hard limits: 10 steps, 6 tool calls, and a time budget per question. If the model is unavailable, the answer falls back to the data-only facts.

## Tech stack

| Layer | Technology |
|---|---|
| Frontend | **Next.js 16** (App Router), **React 19**, **TypeScript** (strict), **Tailwind CSS 4**, **Recharts 3**, lucide-react |
| Backend API | **Python 3.12**, **FastAPI**, **Pydantic 2**, **SQLAlchemy 2**, psycopg 3, Uvicorn |
| Database | **PostgreSQL 16** with **pgvector 0.8** (schemas: `ops`, `analytics`, `knowledge`, `app`, `audit`), plain-SQL migrations |
| AI orchestration | **LangGraph** (bounded state graph), custom provider adapters |
| LLM runtime | **Ollama** (local, CPU) with **qwen2.5:3b**; optional OpenAI-compatible provider (off by default) |
| Embeddings / RAG | **bge-m3** (multilingual, 1024-d), pgvector HNSW + Postgres full-text search, reciprocal-rank fusion |
| SQL safety | **sqlglot** AST validation + read-only Postgres role + statement timeout + row cap |
| Auth | Seeded demo users, PBKDF2 password hashes, signed bearer tokens (itsdangerous), 4-level RBAC |
| Testing | **pytest** (463 tests), **Vitest** (13), **Playwright** E2E (9) |
| Packaging | Docker Compose (database), Dockerfiles for API and web, one-click Windows launcher |

## Getting started

### Prerequisites

- Docker Desktop, Python 3.12, Node.js ≥ 22.12
- Optional for the Copilot's AI summaries: [Ollama](https://github.com/ollama/ollama/releases) with `qwen2.5:3b` and `bge-m3`. Without it, everything works and the Copilot answers with data-only summaries.

### Install

```powershell
git clone https://github.com/strng-fer/supply-chain-intelligence-copilot.git
cd supply-chain-intelligence-copilot
Copy-Item .env.example .env          # set SCIC_DB_PORT and the DB URLs if port 5432 is taken

docker compose up -d db

cd backend
py -3.12 -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
.\.venv\Scripts\python -m app.db.migrate
.\.venv\Scripts\python -m app.db.seed --data-dir ../data/generated
cd ..

cd apps/web
npm ci
npm run build
cd ../..

# optional, for AI summaries
ollama pull qwen2.5:3b
ollama pull bge-m3
```

### Run

Double-click **`Start-Copilot.bat`** (Windows), or:

```powershell
.\scripts\start_all.ps1      # starts DB, Ollama, API (:8000) and web (:3000), opens the browser
.\scripts\stop_all.ps1
```

Open http://127.0.0.1:3000.

| User | Password | Role | Can |
|---|---|---|---|
| `viewer` | `viewer-demo` | Viewer | Read dashboards |
| `analyst` | `analyst-demo` | Analyst | + Copilot, reports, create/submit recommendations |
| `manager` | `manager-demo` | Manager | + approve/reject, audit log |
| `admin` | `admin-demo` | Admin | + users, knowledge sources, system health |

Demo logins only work with `APP_ENV=development`.

Full setup, Docker Compose option and a 10-step demo script: **[docs/SETUP.md](docs/SETUP.md)**

## Testing

```powershell
cd backend;  .\.venv\Scripts\python -m pytest -q                      # 463 tests (needs the DB container)
cd apps/web; npm run typecheck; npm run lint; npm run test -- --run   # 13 unit tests
cd apps/web; npx playwright test                                       # 9 E2E tests (app must be running)
python scripts/validate_demo_data.py                                   # dataset integrity
```

Results by acceptance ID: **[docs/ACCEPTANCE_RESULTS.md](docs/ACCEPTANCE_RESULTS.md)**

## Project structure

```text
apps/web/              Next.js frontend (pages, components, E2E tests)
backend/
  app/analytics/       KPI services (read analytics views only)
  app/domain/          inventory, logistics, procurement
  app/ai/              providers, SQL guard, RAG, KPI templates, LangGraph workflow, prompts
  app/knowledge/       SOP parsing, chunking, indexing
  app/approvals/       recommendation state machine
  app/reports/         weekly report + exports
  sql/migrations/      schema, roles, analytics views
  tests/               data, API, AI tests
data/generated/        synthetic CSV dataset (seed 42, as of 2026-12-06)
data/knowledge_base/   demo SOPs used by the Copilot
docs/                  business case, PRD, design, contracts, setup, results
scripts/               data generator/validator, start/stop scripts
```

## Documentation

| Document | Content |
|---|---|
| [BUSINESS_CASE.md](docs/BUSINESS_CASE.md) | Business problem, users, solution, value hypotheses, risks |
| [PRD.md](docs/PRD.md) | Product requirements and user journeys |
| [PRODUCT_DESIGN.md](docs/PRODUCT_DESIGN.md) | Screens, UX rules, design tokens |
| [TECHNICAL_BLUEPRINT.md](docs/TECHNICAL_BLUEPRINT.md) | Architecture and AI workflow design |
| [CONTRACTS.md](docs/CONTRACTS.md) | Frozen schema, KPI formulas, filter semantics, API and Copilot contracts |
| [DATA_DICTIONARY.md](docs/DATA_DICTIONARY.md) | Entities, fields, KPI glossary |
| [SECURITY_PRIVACY.md](docs/SECURITY_PRIVACY.md) | Guardrails for SQL, RAG, approvals and data |
| [SETUP.md](docs/SETUP.md) | Installation and demo script |
| [ACCEPTANCE_RESULTS.md](docs/ACCEPTANCE_RESULTS.md) | Test results per acceptance criterion |
| [KNOWN_LIMITATIONS.md](docs/KNOWN_LIMITATIONS.md) | What is not verified or not supported |
| [SPECIFICATION_BASELINE.md](SPECIFICATION_BASELINE.md) · [DECISION_LOG.md](DECISION_LOG.md) | Approved scope and every decision made during the build |

## Limitations

- On a CPU-only laptop the local 3B model needs **about 40–130 s per Copilot answer**; the 60 s target needs a GPU or a hosted model. Dashboards are instant.
- The 3B model's summary wording can be imprecise. The numbered facts, computed by code, are authoritative.
- Docker image builds for the API and web are written but were not verified (Docker Hub was unreachable during development). The database runs in Docker; the API and web run as local processes.
- Synthetic data only; no live ERP/WMS/TMS connectors.

More in [docs/KNOWN_LIMITATIONS.md](docs/KNOWN_LIMITATIONS.md).

## Roadmap

Read-only ERP/WMS/TMS connectors · document upload (PDF/DOCX) · validated forecasting · what-if scenarios · notifications · SSO and multi-tenant support · carefully gated write-back actions.

---

*Built as an AI-engineering portfolio project. All data is synthetic and must not be presented as real company performance.*
