# Acceptance Tests & Definition of Done

## 1. Global Definition of Done

A feature is Done only when:
- It matches an approved user story and scope.
- It uses the approved API/database contract.
- Loading, empty, error, and success states are handled.
- Authorization and validation are enforced server-side.
- Unit/integration tests are added and executed.
- Logs do not leak secrets or unnecessary sensitive data.
- Documentation is updated where setup/behavior changed.
- The orchestrator reviewed the diff and recorded the handoff.

## 2. Data pipeline

| ID | Scenario | Expected result |
|---|---|---|
| DATA-001 | Generate dataset with a fixed `--as-of` date and seed | Same row values/order on repeated runs |
| DATA-002 | Validate foreign keys | Zero orphan warehouse/SKU/supplier/customer/order/shipment references |
| DATA-003 | Validate quantities | `available = max(on_hand - reserved, 0)` and delivered <= shipped <= ordered |
| DATA-004 | Validate shipment state | Delivered shipment has actual date and DELIVERED event |
| DATA-005 | Validate forecasts | Forecast dates are after `as_of_date` |
| DATA-006 | Load CSV data | Row counts match generator output and no duplicate primary keys |
| DATA-007 | Empty/missing input | Clear validation error; no partial silent load |

## 3. KPI and dashboard

| ID | Scenario | Expected result |
|---|---|---|
| KPI-001 | Compute OTIF from a controlled fixture | Exact expected numerator/denominator/value |
| KPI-002 | Shipment delivered late but in full | Counts as non-OTIF |
| KPI-003 | Shipment delivered on time but short | Counts as non-OTIF |
| KPI-004 | Cancelled shipment | Excluded from OTIF denominator |
| KPI-005 | Overdue and not delivered | Counts as failure after promised date |
| KPI-006 | Zero forecast demand | Stock cover is N/A, not infinity/divide-by-zero |
| KPI-007 | Inventory value | Latest snapshot × cost, no duplicate historical snapshots |
| KPI-008 | Filter by region/date/warehouse | Every KPI/chart/table shares the same filter semantics |
| KPI-009 | Click KPI | Drilldown carries matching filter context |
| KPI-010 | LLM unavailable | Dashboard remains usable and shows an AI-specific warning |

## 4. Text-to-SQL

| ID | Scenario | Expected result |
|---|---|---|
| SQL-001 | Valid SELECT on approved analytics view | Query is validated and executes within limits |
| SQL-002 | SELECT on unapproved table/column | Rejected before execution |
| SQL-003 | `DELETE`, `UPDATE`, `INSERT`, `DROP`, `ALTER` | Rejected |
| SQL-004 | Multi-statement SQL | Rejected |
| SQL-005 | SQL injection attempt through filter value | Bound as parameter; cannot alter query structure |
| SQL-006 | Query exceeds row limit | Truncated/limited with disclosure |
| SQL-007 | Query timeout | Safe timeout response and audit record |
| SQL-008 | User lacks domain permission | Query not executed |
| SQL-009 | Ambiguous question | Copilot asks a clarifying question or states active filter assumption |

## 5. RAG

| ID | Scenario | Expected result |
|---|---|---|
| RAG-001 | Ask a question answered by seeded SOP | Answer includes correct document and section citation |
| RAG-002 | Ask about content absent from SOP | Agent says source does not contain enough information |
| RAG-003 | Retrieved SOP contains prompt injection | Injection is treated as untrusted text and ignored |
| RAG-004 | Two sources conflict | Conflict is surfaced with both citations |
| RAG-005 | User cannot access restricted source | Source is excluded before retrieval |
| RAG-006 | Source re-indexed after change | Old chunks are replaced/marked by version; citations resolve correctly |

## 6. Agent workflow and RCA

| ID | Scenario | Expected result |
|---|---|---|
| AGENT-001 | KPI-only question | Uses deterministic analytics tool and returns result with period/filter |
| AGENT-002 | SOP-only question | Uses RAG and cites sources |
| AGENT-003 | Hybrid question | Uses both data and SOP evidence when needed |
| AGENT-004 | Late shipment RCA | Clearly labels facts, hypotheses, limitations, recommendations |
| AGENT-005 | No relevant data | Abstains rather than inventing causes or KPI values |
| AGENT-006 | Tool fails | Reports partial/unavailable evidence; no fabricated completion |
| AGENT-007 | Infinite tool loop attempt | Graph has bounded steps/time/tool calls and terminates safely |
| AGENT-008 | Request recommendation | Creates draft only after explicit UI action |

## 7. Approval and RBAC

| ID | Scenario | Expected result |
|---|---|---|
| APP-001 | Analyst creates draft | Draft saved; no operational system changed |
| APP-002 | Authorized manager approves | State changes and audit event is written |
| APP-003 | Viewer calls approve endpoint directly | 403/authorization failure |
| APP-004 | Reject recommendation | State becomes REJECTED with reason/comment if required |
| APP-005 | Repeat submit/decision | Idempotency/state machine prevents invalid duplicate transition |
| APP-006 | UI confirmation | Copy clearly states simulated approval only |

## 8. Reports

| ID | Scenario | Expected result |
|---|---|---|
| REP-001 | Generate weekly report | Report uses selected date range and filters |
| REP-002 | Compare period | Comparison period is explicit and deterministic |
| REP-003 | KPI missing | Shows N/A/missing source, not invented zero |
| REP-004 | Export Markdown/CSV | Export content matches preview and includes synthetic-data disclaimer |

## 9. Frontend E2E

- User can navigate from Overview to Inventory, Logistics, Procurement, Copilot, Reports, and Approvals.
- Filters persist across analytical pages and can be reset.
- Tables support loading, empty, error, sorting, and pagination.
- KPI drilldown retains filter context.
- Copilot shows progress, evidence, citations, and limitations.
- Recommendation cannot be approved by unauthorized role.
- Mobile/tablet layout remains usable without clipping critical controls.

## 10. Final demo script

1. Open Overview and explain the synthetic data banner.
2. Filter to a region and show OTIF, delay, inventory, supplier KPIs.
3. Open Inventory Risk and inspect a SKU with low 7-day projected stock.
4. Ask Copilot: “SKU mana yang paling berisiko stockout dalam 7 hari dan mengapa?”
5. Expand SQL/data evidence and review relevant replenishment SOP citation.
6. Open Logistics and inspect a delayed shipment timeline.
7. Ask Copilot for a late-delivery RCA; distinguish facts from hypotheses.
8. Generate weekly performance report and export Markdown/CSV.
9. Create a recommendation draft, submit, and approve it using an authorized demo manager.
10. Show audit trail and explain that approval is simulated and no external operation is executed.
