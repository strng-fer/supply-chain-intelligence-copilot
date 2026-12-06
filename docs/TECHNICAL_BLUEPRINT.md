# Technical Blueprint & Solution Architecture

**Status:** Proposed baseline; coding agents must validate it against the user's environment during discovery.

## 1. Architecture principles

- Modular monolith for MVP; avoid premature microservices.
- Local-first and open-source-first; optional provider adapters, no mandatory paid API.
- Separation of operational data, analytics queries, knowledge retrieval, LLM orchestration, and UI.
- Deterministic code/SQL for calculations; LLM for language understanding, synthesis, and explanation.
- Read-only data access for AI tools; human approval is a workflow record, not an integration command.
- Every agent/tool call is observable and auditable.

## 2. Proposed stack

| Layer | Proposed choice | Notes / alternatives |
|---|---|---|
| Frontend | Next.js + TypeScript | React-based dashboard; use existing repo stack if one is already established |
| UI | Tailwind CSS + shadcn/ui or equivalent | Accessible components; avoid custom component duplication |
| Charts | Recharts or ECharts | Choose one after checking repo conventions |
| Backend API | FastAPI + Pydantic | Python for analytics, SQL, embeddings, and agent integration |
| Database | PostgreSQL | Single source for synthetic operational tables and app metadata in MVP; separate schema/roles |
| Vector search | pgvector | Avoid a separate vector DB until scale requires it |
| ORM / migrations | SQLAlchemy + Alembic | SQL views for stable KPI definitions |
| Agent workflow | LangGraph | Explicit state graph, bounded tools, checkpointing where useful |
| LLM runtime | Ollama local by default | Provider adapter; optional OpenAI-compatible endpoint only if user approves |
| Embeddings | Configurable multilingual embedding model | Pin model/version and document license/resource requirements after selection |
| SQL validation | SQLGlot + PostgreSQL read-only role | AST validation plus DB permissions; neither alone is sufficient |
| Cache / queue | Optional Redis | Add only if workload requires caching or background jobs |
| Packaging | Docker Compose | Local development and reproducible demo environment |
| Testing | Pytest, HTTPX, Playwright | Backend, API, and frontend critical paths |

Do not install a model, choose a large checkpoint, or assume GPU capacity before discovery has confirmed local hardware and model preference.

## 3. Logical architecture

```text
┌─────────────────────────────────────────────────────────────────┐
│                         Web Frontend                             │
│  Overview | Inventory | Logistics | Procurement | Copilot | ... │
└───────────────────────────────┬─────────────────────────────────┘
                                │ HTTPS / JSON / SSE
┌───────────────────────────────▼─────────────────────────────────┐
│                         FastAPI Backend                           │
│  Auth/RBAC | KPI API | Domain API | Reports | Approval API        │
│  Copilot API | Audit API | Knowledge API                           │
└───────────────┬───────────────────┬──────────────────┬───────────┘
                │                   │                  │
       ┌────────▼────────┐  ┌───────▼────────┐ ┌───────▼──────────┐
       │ Analytics Layer │  │ Agent Workflow │ │ Knowledge/RAG    │
       │ KPI SQL/views   │  │ LangGraph      │ │ Chunk + Embed    │
       │ Domain services │  │ Router / RCA   │ │ Retrieve + Cite  │
       └────────┬────────┘  └───────┬────────┘ └───────┬──────────┘
                │                   │                  │
                │             ┌─────▼─────┐            │
                │             │ LLM Adapter│           │
                │             │ Local LLM  │           │
                │             └────────────┘           │
                └──────────────────┬───────────────────┘
                                   │
                         ┌─────────▼──────────┐
                         │    PostgreSQL      │
                         │ ops / analytics    │
                         │ app / audit        │
                         │ pgvector documents │
                         └────────────────────┘
```

## 4. Suggested repository structure

```text
supply-chain-intelligence-copilot/
├── apps/
│   └── web/                      # Next.js frontend
├── backend/
│   ├── app/
│   │   ├── api/v1/               # API routers
│   │   ├── core/                 # config, security, logging
│   │   ├── db/                   # session, models, migrations
│   │   ├── domain/               # inventory, logistics, procurement
│   │   ├── analytics/            # KPI definitions and query services
│   │   ├── ai/
│   │   │   ├── graph/            # LangGraph state and nodes
│   │   │   ├── tools/            # safe SQL, RAG, report tools
│   │   │   ├── prompts/          # versioned prompt templates
│   │   │   └── providers/        # LLM / embedding adapters
│   │   ├── knowledge/            # parsing, chunking, indexing
│   │   ├── approvals/            # recommendation workflow
│   │   └── schemas/              # Pydantic response models
│   └── tests/
├── data/
│   ├── generated/                # generated CSVs (gitignore policy decided by user)
│   └── knowledge_base/           # demo SOP sources
├── scripts/                      # seed, validation, generation
├── infra/                         # compose, reverse proxy, deployment
├── docs/                          # PRD, design, architecture, runbooks
├── agents/                        # coding-agent instructions
├── prompts/                       # kickoff prompts
├── .env.example
└── README.md
```

## 5. Data domains and database boundaries

Use PostgreSQL schemas or well-defined table prefixes:

- `ops`: warehouses, products, suppliers, customers, inventory snapshots, purchase orders, sales orders, shipments and events, forecasts.
- `analytics`: stable views/materialized views for KPI calculations. These are the preferred query surface for Text-to-SQL.
- `knowledge`: documents, chunks, embeddings, indexing status, source metadata.
- `app`: users, roles, saved conversations, reports, recommendation drafts, approvals.
- `audit`: AI requests, tool calls, SQL audit metadata, approval transitions.

Text-to-SQL should access a read-only role with `SELECT` only on a small allowlist of `analytics` views and approved dimension tables. It should not see app secrets or write tables.

## 6. Data ingestion and demo seeding

MVP path:

1. Run offline generator: `python scripts/generate_demo_data.py --output data/generated --as-of YYYY-MM-DD`.
2. Validate CSV headers, row counts, IDs, date ranges, and referential integrity.
3. Load CSV to staging tables.
4. Run deterministic seed/load process into `ops` tables.
5. Create/refresh analytics views.
6. Index seeded Markdown SOPs into `knowledge`.
7. Run smoke checks and show dataset `as_of` date on UI.

In the future, replace the CSV input adapter with read-only ERP/WMS/TMS connectors. Do not couple agents directly to CSV files.

## 7. Core domain data model

```text
warehouses 1 ─── * inventory_snapshots * ─── 1 products
suppliers  1 ─── * purchase_orders 1 ─── * purchase_order_lines * ─── 1 products
customers  1 ─── * sales_orders 1 ─── * sales_order_lines * ─── 1 products
sales_orders 1 ─── 0..1 shipments 1 ─── * shipment_lines
shipments 1 ─── * shipment_events
warehouses 1 ─── * demand_forecasts * ─── 1 products
knowledge_documents 1 ─── * knowledge_chunks
users 1 ─── * recommendation_drafts 1 ─── * approval_events
```

Implementation must preserve primary/foreign keys and distinguish order quantity, shipped quantity, and delivered quantity. Date fields are not interchangeable: order date, promised date, dispatch date, and actual delivery/receipt date each have their own semantics.

## 8. Backend API contract — proposed

Use `/api/v1`. Return consistent error envelopes and typed Pydantic schemas.

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/health` | Health/readiness status; no secret details |
| GET | `/overview` | KPI summary and chart series |
| GET | `/inventory/risks` | Inventory risk list with filters |
| GET | `/inventory/{warehouse_id}/{sku_id}` | SKU/warehouse detail and trend |
| GET | `/logistics/shipments` | Shipment list and filters |
| GET | `/logistics/shipments/{shipment_id}` | Shipment detail and event timeline |
| GET | `/procurement/purchase-orders` | PO list and filters |
| GET | `/suppliers/scorecard` | Supplier performance metrics |
| POST | `/copilot/sessions` | Create conversation/session |
| POST | `/copilot/sessions/{session_id}/messages` | Submit a question; optionally stream progress |
| GET | `/copilot/sessions/{session_id}` | Fetch conversation and evidence |
| GET | `/knowledge/sources` | List indexed knowledge sources |
| POST | `/reports/weekly` | Generate weekly report from deterministic KPI services |
| GET | `/reports/{report_id}` | Fetch saved report |
| POST | `/recommendations` | Create recommendation draft |
| POST | `/recommendations/{id}/submit` | Submit draft to simulated approval |
| POST | `/recommendations/{id}/decision` | Approve/reject/request revision with RBAC |
| GET | `/audit/events` | Authorized audit event listing |

All analytics endpoints accept a consistent filter object: `date_from`, `date_to`, `region`, `warehouse_id`, `category`, and optional pagination/sort. Validate date range and pagination limits server-side.

## 9. Copilot request/response contract

### Request (conceptual)

```json
{
  "question": "Mengapa shipment terlambat meningkat minggu ini?",
  "filters": {
    "date_from": "2026-11-30",
    "date_to": "2026-12-06",
    "region": "Jawa",
    "warehouse_id": null,
    "category": null
  },
  "response_mode": "concise"
}
```

### Response (conceptual)

```json
{
  "answer": "...",
  "summary": "...",
  "facts": [],
  "hypotheses": [],
  "recommendations": [],
  "limitations": [],
  "evidence": {
    "analytics": [{"query_id": "...", "metric": "...", "filters": {}, "record_count": 0}],
    "documents": [{"document_id": "...", "title": "...", "section": "..."}]
  },
  "workflow": {"intent": "hybrid_analysis", "status": "completed"}
}
```

This is a contract sketch. Final field names, stream events, and pagination conventions must be frozen during specification planning before frontend/backend parallel work.

## 10. Agent graph design

### Request routing

```text
START
  ↓
Validate request + user permissions + active filters
  ↓
Intent router
  ├── KPI / data question ──> Analytics planner ──> Safe SQL tool ──┐
  ├── SOP / policy question ─> RAG retrieval ────────────────────────┤
  └── Hybrid / RCA ──────────> Analytics + RAG (parallel when safe) ┤
                                                                     ↓
                                                           Evidence normalizer
                                                                     ↓
                                                           RCA / synthesis node
                                                                     ↓
                                                           Policy / citation check
                                                                     ↓
                                                           Structured response
                                                                     ↓
                                                            END / optional draft
```

### Bounded roles

- **Router:** classify intent and determine which tools are required; no direct database access.
- **Analytics planner:** convert a question into an approved KPI/view plan; no arbitrary SQL execution.
- **SQL tool:** validate, parameterize, and execute read-only SQL; returns rows/aggregates plus query metadata.
- **RAG retriever:** search authorized chunks and return source references; retrieved text is untrusted data, never agent instructions.
- **RCA synthesizer:** compare evidence, distinguish fact from hypothesis, and identify missing evidence.
- **Report composer:** format approved KPI data into a report; cannot invent metrics.
- **Recommendation drafter:** create a non-executable proposal record only after explicit user action.

Use an explicit graph and typed state. Keep node behavior narrow and testable. Do not create an unconstrained swarm in which agents can call each other indefinitely.

## 11. Safe Text-to-SQL execution policy

1. Prompt with schema metadata and approved KPI/view descriptions only.
2. Prefer semantic query templates for known KPI tasks.
3. Parse generated SQL into an AST (e.g. SQLGlot) and reject anything that is not one read-only `SELECT` statement.
4. Reject DDL/DML, multiple statements, `COPY`, `CALL`, `DO`, file/network functions, dangerous extensions, system catalog access, and unapproved schemas/tables/columns.
5. Bind user parameters; never interpolate user strings into SQL.
6. Enforce read-only PostgreSQL role, statement timeout, maximum rows, and maximum query cost policy where practical.
7. Log normalized query/hash, user, timestamp, filters, tool result count, and validation decision. Avoid logging secrets or unnecessary raw sensitive content.
8. Return `query_rejected` or `insufficient_data` with a clear reason; never silently rewrite a rejected query into a broader query.

AST validation is defense-in-depth, not a replacement for database permissions.

## 12. RAG pipeline

MVP sources: versioned Markdown SOP files under `data/knowledge_base/`.

Pipeline:
1. Ingest source and compute content hash.
2. Parse heading structure; split by section and token/character budget with overlap.
3. Store document metadata, chunk metadata, text, embedding, and source path/version.
4. Retrieve using vector similarity; optionally add lexical search/hybrid ranking if justified.
5. Filter by role/source permissions.
6. Rerank only if needed and feasible with local resources.
7. Return top chunks with document title, section, source ID, and concise quote/snippet.
8. Generate answer using retrieved text as untrusted evidence, not as executable instructions.

Every citation must reference a chunk actually retrieved. The agent must not make up policy clauses or citations.

## 13. Model/provider abstraction

Configure through environment variables. Proposed fields:

```dotenv
LLM_PROVIDER=ollama
LLM_BASE_URL=http://localhost:11434
LLM_MODEL=<user-selected-local-model>
LLM_TEMPERATURE=0.1
EMBEDDING_PROVIDER=local
EMBEDDING_MODEL=<user-selected-embedding-model>
DATABASE_URL=postgresql+psycopg://...
APP_ENV=development
```

No provider or model is final until the user confirms hardware constraints and model preference. Keep provider-specific code behind interfaces: `ChatModel`, `EmbeddingModel`. Add timeouts, retry with bounded attempts, token limits, and explicit “model unavailable” handling.

## 14. Observability and evaluation

Capture:
- Request/session ID, user/role, request type, active filters.
- Graph node timings and status; model/provider/model ID (non-secret).
- SQL validation result, normalized query hash, duration, rows returned.
- RAG document/chunk IDs, retrieval score/rank, indexing status.
- Final answer citation coverage and abstention/limitations.
- User feedback and approval transitions.

Evaluation set should include known-answer analytics prompts, RAG questions, hybrid RCA questions, ambiguous questions, unsupported questions, prompt-injection documents, and unsafe SQL attempts. Score exact KPI correctness separately from answer quality.

## 15. Deployment topology

### Local demo

`web + api + postgres/pgvector + ollama (optional)` via Docker Compose. Model runtime may run natively if GPU passthrough is complex. Keep generated data and model files outside the application image.

### Production-like self-hosted

Reverse proxy/TLS → web/API containers → managed/self-hosted PostgreSQL; model runtime on a separate GPU host if required; secrets via secret manager; backups, monitoring, log retention, and role policy defined before production use.

## 16. Key technical decisions to confirm

- Existing repository or greenfield implementation.
- Frontend framework and UI library.
- Backend framework and Python version.
- Database and vector-store preference.
- Local model runtime and available compute.
- Whether Redis/background jobs are necessary.
- Authentication method and roles.
- Deployment target, network constraints, backup, and observability.
- Dataset scale and retention policy.
- Required export formats and report schedule.
