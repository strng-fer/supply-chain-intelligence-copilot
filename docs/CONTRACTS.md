# Frozen Interface Contracts (Checkpoint B)

Status: FROZEN 2026-12-06. Changes need a Decision Log entry; material changes need user approval.
Machine-readable API contract: `docs/openapi.json`, exported from the backend after M3. If it disagrees with this file, stop and resolve.

## 1. Repository layout

```text
backend/                     FastAPI app (Python 3.12)
  app/core/                  config, security, logging, errors
  app/db/                    engine/session, migrate.py, seed.py
  app/analytics/             KPI services (query analytics views only)
  app/domain/                inventory, logistics, procurement services
  app/api/v1/                routers
  app/schemas/               Pydantic models (source of docs/openapi.json)
  app/ai/providers/          ChatModel / EmbeddingModel adapters
  app/ai/tools/              sql_guard, sql_tool, kpi_tools, rag_tool
  app/ai/graph/              LangGraph state + nodes
  app/ai/prompts/            versioned prompt templates
  app/knowledge/             markdown parsing, chunking, indexing
  app/approvals/             recommendation state machine
  app/reports/               weekly report builder + exports
  sql/migrations/NNN_*.sql   ordered plain-SQL migrations
  tests/                     pytest
apps/web/                    Next.js App Router + TS + Tailwind + Recharts
data/test_fixtures/          KPI fixtures, prompt-injection SOP (not indexed by default)
docker-compose.yml           db, api, web; ollama under profile `ai`
```

## 2. Database

PostgreSQL 16 + pgvector. Schemas `ops`, `analytics`, `knowledge`, `app`, `audit`.

Roles:
- `scic_admin`: owner, runs migrations.
- `scic_app`: runtime. SELECT on ops/analytics/knowledge; write on app/knowledge; INSERT+SELECT only on audit.
- `scic_reader`: AI Text-to-SQL only. USAGE on `analytics`, SELECT on allowlisted views. `default_transaction_read_only=on`, `statement_timeout=5000`.

`ops`: one table per CSV, same column names, typed per DATA_DICTIONARY, with PK/FK and CHECKs (`available_units = greatest(on_hand-reserved,0)`, `delivered<=shipped<=ordered`, `received<=ordered`, unique snapshot date×warehouse×sku). Plus `ops.dataset_metadata(key text pk, value jsonb)` from `metadata.json`.

`AS_OF` = `analytics.as_of_date()` = dataset `as_of_date` (DEC-006).

## 3. Analytics views (KPI source of truth)

**`analytics.v_shipment_performance`** (grain: shipment). Columns: `shipment_id, sales_order_id, customer_id, warehouse_id, warehouse_name, region` (origin warehouse region), `destination_city, destination_region, carrier_name, transport_mode, dispatch_date, promised_delivery_date, actual_delivery_date, status, delay_reason_code, ordered_qty, shipped_qty, delivered_qty, categories text[], is_cancelled, is_due, is_on_time, is_in_full, is_otif, is_late, delay_days, event_count, has_scan_gap`.
- `is_due` = not cancelled AND (actual_delivery_date not null OR promised_delivery_date < AS_OF)
- `is_on_time` = actual_delivery_date not null AND actual_delivery_date <= promised_delivery_date
- `is_in_full` = sum(delivered_qty) = sum(ordered_qty)
- `is_otif` = is_due AND is_on_time AND is_in_full
- `is_late` = is_due AND NOT is_on_time
- `delay_days` = greatest(coalesce(actual, AS_OF) - promised, 0) if is_late else 0
- `has_scan_gap` = status in (IN_TRANSIT, DELAYED, DELIVERED) without DISPATCHED event, or DELIVERED without OUT_FOR_DELIVERY. Data-quality signal only.

**`analytics.v_po_line_performance`** (grain: PO line): `po_line_id, po_id, supplier_id, supplier_name, warehouse_id, region, sku_id, category, ordered_qty, received_qty, outstanding_qty, promised_receipt_date, actual_receipt_date, line_status, po_status, is_cancelled, is_eligible, is_on_time, is_in_full, lead_time_variance_days`.
- `is_eligible` = line_status <> CANCELLED AND (actual_receipt_date not null OR promised_receipt_date < AS_OF)
- `is_on_time` = actual not null AND actual <= promised; `is_in_full` = received >= ordered
- `lead_time_variance_days` = actual - promised (null if not received)

**`analytics.v_supplier_scorecard`** (grain: supplier, eligible lines): `supplier_id, supplier_name, supplier_category, region, po_count, eligible_lines, on_time_lines, in_full_lines, otd_pct, in_full_pct, avg_lead_time_variance_days, avg_delay_days, short_receipt_qty, score_band`.
Score band (DEC-004): GOOD if otd≥90 and in_full≥95; WATCH if otd≥75 and in_full≥85; POOR otherwise; NA when eligible_lines = 0.

**`analytics.v_inventory_latest`** (grain: warehouse×sku, latest snapshot ≤ AS_OF): `warehouse_id, warehouse_name, region, sku_id, sku_name, category, uom, snapshot_date, on_hand_units, reserved_units, available_units, safety_stock_units, unit_cost_idr, inventory_value_idr` (= on_hand × products.unit_cost_idr).

**`analytics.v_inventory_risk_7d`** (grain: warehouse×sku): v_inventory_latest columns + `confirmed_inbound_7d, forecast_7d, avg_daily_forecast, stock_cover_days, projected_available_7d, shortfall_vs_safety, risk_status`.
- confirmed inbound = PO lines with line_status in (OPEN, IN_TRANSIT, PARTIAL) and promised_receipt_date in (AS_OF, AS_OF+7], qty = ordered - received. Never uses `inbound_open_units`.
- forecast_7d = sum forecast_qty for dates AS_OF+1..AS_OF+7; avg_daily = forecast_7d/7
- stock_cover_days = available / avg_daily, NULL when avg_daily = 0
- projected = available + inbound - forecast; shortfall = projected - safety_stock
- risk_status: CRITICAL if projected < 0; AT_RISK if projected < safety_stock; OK otherwise

**`analytics.v_po_open_risk`**: v_po_line_performance rows where line not RECEIVED/CANCELLED, plus `is_overdue` (promised < AS_OF and outstanding > 0).

**`analytics.v_daily_kpi_trend`** (grain: promised_delivery_date × warehouse_id): `day, warehouse_id, region, due_count, otif_count, late_count, ordered_qty, delivered_qty`.

## 4. Filter semantics (identical on every page, KPI, chart, table, report, Copilot)

| Param | Meaning |
|---|---|
| `date_from`, `date_to` | Default AS_OF-29 .. AS_OF. Max span 120 days; date_from ≤ date_to. Shipments filter on `promised_delivery_date`; PO lines on `promised_receipt_date`. Inventory risk is always at AS_OF; inventory history uses `snapshot_date`. |
| `region` | Origin/destination warehouse region (`warehouses.region`). |
| `warehouse_id` | Warehouse (origin for shipments, destination for POs). |
| `category` | Product category. Shipments: shipment has ≥1 line in category. PO/inventory: line/SKU category. |

KPI formulas over a filtered cohort:
- OTIF % = count(is_otif) / count(is_due)
- Fill rate % = sum(delivered_qty)/sum(ordered_qty) over non-cancelled shipments with promised date in range
- Delay rate % = count(is_late)/count(is_due); Delayed shipments = count(is_late)
- Supplier OTD % = on_time/eligible; In-full % = in_full/eligible
- Inventory value = sum(inventory_value_idr) from v_inventory_latest
- Stockout risk = count of v_inventory_risk_7d rows with AT_RISK or CRITICAL
Zero denominator → value `null`, status `na`. Never 0.

## 5. API conventions

- Base path `/api/v1`. JSON. Auth: `Authorization: Bearer <token>` (all endpoints except `/health` and `/auth/login`).
- List responses: `{ "items": [...], "total": n, "page": 1, "page_size": 50 }`. Query params `page` (≥1), `page_size` (1..200, default 50), `sort`, `order` (`asc|desc`). Unknown sort field → 422.
- Every analytics response has `meta`: `{ as_of_date, filters, synthetic: true, generated_at }`.
- KPI value object: `{ key, label, value: number|null, unit: "%"|"IDR"|"count"|"days", numerator, denominator, status: "ok"|"na", definition }`.
- Error envelope: `{ "error": { "code", "message", "details", "request_id" } }`.

| code | HTTP |
|---|---|
| VALIDATION_ERROR | 422 |
| UNAUTHORIZED | 401 |
| FORBIDDEN | 403 |
| NOT_FOUND | 404 |
| INVALID_TRANSITION | 409 |
| QUERY_REJECTED | 400 |
| AI_UNAVAILABLE | 503 |
| INTERNAL_ERROR | 500 |

## 6. Endpoints and minimum role

| Method | Path | Role |
|---|---|---|
| GET | /health | public |
| POST | /auth/login, GET /auth/me | public / any |
| GET | /meta (as_of, regions, warehouses, categories, carriers, suppliers) | VIEWER |
| GET | /overview | VIEWER |
| GET | /inventory/risks, /inventory/{warehouse_id}/{sku_id} | VIEWER |
| GET | /logistics/summary, /logistics/shipments, /logistics/shipments/{id} | VIEWER |
| GET | /procurement/summary, /procurement/purchase-orders, /procurement/purchase-orders/{id} | VIEWER |
| GET | /suppliers/scorecard | VIEWER |
| POST/GET | /copilot/sessions, /copilot/sessions/{id}, POST /copilot/sessions/{id}/messages (`?stream=true` → SSE) | ANALYST |
| GET | /knowledge/sources | ANALYST; POST /knowledge/reindex ADMIN |
| POST | /reports/weekly, /reports/weekly/pdf; GET /reports, /reports/{id}, /reports/{id}/export?format=md\|csv\|pdf | ANALYST |
| POST | /recommendations; /{id}/submit; /{id}/cancel | ANALYST |
| POST | /recommendations/{id}/decision | MANAGER |
| GET | /recommendations, /recommendations/{id} | VIEWER |
| GET | /audit/events | MANAGER |
| GET | /admin/users, /admin/system | ADMIN |

Demo users (development only): `admin/admin-demo`, `manager/manager-demo`, `analyst/analyst-demo`, `viewer/viewer-demo`.

## 7. Recommendation state machine

Types: `REORDER_SUGGESTION`, `SUPPLIER_ESCALATION`, `DELIVERY_INVESTIGATION`.
Statuses: `DRAFT → PENDING_REVIEW → APPROVED | REJECTED`; `REQUEST_REVISION`: PENDING_REVIEW → DRAFT; cancel: DRAFT|PENDING_REVIEW → CANCELLED (creator or ADMIN).
Reject and request-revision require a comment. Any other transition → 409 INVALID_TRANSITION. Every transition writes `app.approval_events` and `audit.events`. No external side effect ever; UI copy: "Disetujui dalam workflow demo — tidak ada tindakan ke sistem eksternal."

## 8. Copilot contract

Request: `{ question: string (1..1000), filters: Filters, response_mode: "concise"|"detailed" }`.
Response `CopilotAnswer`:
```json
{
  "message_id": "...", "session_id": "...", "question": "...",
  "intent": "kpi_lookup|trend|sop_qa|hybrid_rca|report|unsupported|clarification",
  "status": "completed|partial|abstained|rejected|ai_unavailable",
  "summary": "...",
  "facts": [{"text": "...", "evidence_ids": ["A1"]}],
  "sop_references": [{"text": "...", "citation_ids": ["D1"]}],
  "hypotheses": [{"text": "...", "confidence": "low|medium|high", "evidence_ids": ["A2"]}],
  "recommendations": [{"text": "...", "type": "REORDER_SUGGESTION|...|null", "target": {}}],
  "limitations": ["..."],
  "evidence": {
    "analytics": [{"evidence_id": "A1", "query_id": "...", "title": "...", "sql": "...", "params": {}, "filters": {}, "row_count": 0, "truncated": false, "duration_ms": 0, "columns": [], "rows": []}],
    "documents": [{"citation_id": "D1", "document_id": "...", "chunk_id": "...", "title": "...", "section": "...", "version": "...", "snippet": "...", "score": 0.0, "retrieval": "vector|lexical"}]
  },
  "workflow": {"steps": [{"node": "...", "status": "...", "duration_ms": 0}], "tool_calls": 0, "provider": "...", "model": "..."},
  "filters_applied": {}, "created_at": "..."
}
```
SSE events: `progress` `{node, status, message}`, `result` (CopilotAnswer), `error` (error envelope body). Rows in evidence capped at 50.
Graph limits: max 10 steps, 6 tool calls, 60 s total. Evidence ids must exist in `evidence`; citations must be retrieved chunks; validator drops anything else and adds a limitation.
LLM down: dashboards unaffected; Copilot returns `status=ai_unavailable` with any deterministic evidence already gathered.
Embeddings down: RAG falls back to Postgres full-text search, marked `retrieval: "lexical"`.

## 9. Design tokens

Per `docs/PRODUCT_DESIGN.md` §9: bg `#F6F7F9`, surface `#FFFFFF`, text `#172033`, muted `#667085`, border `#E5E7EB`, accent `#315EFB`, success `#18845B`, warning `#B7791F`, critical `#C43131`, radius 12px, spacing 4/8/12/16/24/32. IDR `Rp 12.500.000`; dates `DD MMM YYYY` (id-ID).
