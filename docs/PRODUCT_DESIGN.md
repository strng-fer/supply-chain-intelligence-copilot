# Product Design & UX Specification

**Status:** Proposed direction; final design decisions are subject to the discovery gate.

## 1. Design intent

Buat aplikasi bergaya enterprise operations console: informatif, tenang, padat data, dan cepat dipindai. Prioritaskan readability dan kejelasan status operasional daripada efek visual. Jangan membuat dashboard terlihat seperti landing page marketing.

**Visual direction:** light-first interface, neutral gray surfaces, dark navy/charcoal text, restrained blue accent, amber for warning, red for critical, green for healthy. Warna status harus selalu disertai label/icon sehingga makna tidak bergantung pada warna saja.

## 2. Information architecture

```text
App
├── Overview
├── Inventory
│   ├── Stock Health
│   ├── Stockout Risk
│   └── SKU / Warehouse Detail
├── Logistics
│   ├── Shipment Overview
│   ├── Delayed Shipments
│   └── Shipment Detail / Event Timeline
├── Procurement
│   ├── Purchase Orders
│   └── Supplier Scorecard
├── AI Copilot
│   ├── Conversation
│   ├── Evidence Panel
│   └── Saved Insights
├── Reports
│   ├── Weekly Performance
│   └── Report History
├── Approvals
│   ├── Pending Recommendations
│   └── Approval Detail
└── Admin (role-gated)
    ├── Users & Roles
    ├── Knowledge Sources
    ├── Audit Log
    └── System Health
```

## 3. Global application shell

- **Left sidebar:** logo/product name, primary navigation, collapsible on smaller screens.
- **Top bar:** current page title/breadcrumb, date-range selector, region, warehouse, category filters, notification indicator, user menu.
- **Main content:** page-specific KPI summary, visualizations, tables, and contextual drilldowns.
- **AI access:** persistent Copilot entry point; on desktop, a side panel may open without losing dashboard context.
- **Global state:** selected date range and filters should persist while navigating pages. Provide a clear “Reset filters” action.
- **Data freshness:** show “Last data refresh” timestamp and “Synthetic demo data” marker in a visible but unobtrusive location.

## 4. Screen specifications

### 4.1 Overview

Purpose: identify material operational exceptions quickly.

Layout:
1. Page heading + date range + filter chips.
2. KPI row: OTIF, Fill Rate, Stockout Risk (SKU count), Inventory Value, Supplier OTD, Delayed Shipments.
3. Trend row: OTIF trend and shipment delay trend.
4. Exception row: stockout-risk SKU list and delayed shipment list.
5. Breakdown row: performance by region/warehouse and category mix.
6. Copilot prompt suggestions such as “Jelaskan penyebab shipment terlambat minggu ini” and “SKU dengan risiko stockout tertinggi”.

Interactions:
- KPI click opens detail page with equivalent filters.
- Chart click filters/drills into a region or period.
- Exception row opens detail drawer/page.
- AI action passes current filter context to Copilot.

### 4.2 Inventory

Purpose: show stock position and future risk.

Primary KPI: total on-hand, reserved, available, inbound within 7 days, inventory value, at-risk SKU-location count.

Table columns: SKU, product, category, warehouse, on-hand, reserved, available, safety stock, forecast/day, stock cover days, inbound 7d, projected stock after 7d, risk status, snapshot timestamp.

Filters: region, warehouse, category, risk status, SKU search. Sorting should prioritize critical risk by default. Provide SKU detail view with 30-day stock history and 14-day forecast.

### 4.3 Logistics

Purpose: find shipment bottlenecks and delivery exceptions.

Primary KPI: shipments due, delivered, in transit, delayed, OTIF, delay rate.

Charts: shipments by status, on-time trend, delivery lead time by carrier, delay by origin warehouse/region.

Shipment table: shipment ID, sales order ID, origin warehouse, destination city/region, carrier, promised date, actual date, delay days, ordered qty, delivered qty, status.

Detail view: chronological event timeline, line quantities, exception notes, and related order/customer references. Show missing event scans as an observed data gap, not a proven cause of delay.

### 4.4 Procurement & Suppliers

Purpose: identify incoming material/supply risks and vendor performance.

Procurement overview: open PO, overdue PO, in-transit PO, received PO, short-received lines, average lead-time variance.

Supplier scorecard: supplier, category, PO count, OTD, in-full rate, average lead time, average delay days, short-receipt quantity, score band. Score bands must be computed using documented thresholds, not LLM judgment.

PO detail: PO dates, expected receipt, supplier, warehouse, ordered vs received quantity, line status, receipt date, lead-time variance.

### 4.5 AI Copilot

Purpose: answer operational questions with traceable evidence.

Conversation layout:
- Chat history and prompt composer.
- Suggested prompts grouped by Inventory, Logistics, Procurement, and Reports.
- Response sections: **Ringkasan**, **Temuan dari data**, **Referensi SOP**, **Kemungkinan penyebab**, **Rekomendasi**, **Keterbatasan**.
- Evidence drawer/panel: SQL query (collapsed by default), query time, active filters, affected records, document citations, agent/tool trace in developer mode.

Interaction rules:
- Show a clear progress state for multi-step analysis.
- Allow user to expand SQL preview and inspect returned rows or aggregate summary.
- If a question lacks a period or scope, use active global filters and state that assumption in the answer; ask a clarification when ambiguity materially changes interpretation.
- Distinguish verified facts from hypotheses.
- Provide a “Create recommendation draft” action only when a concrete recommendation exists. It opens a confirmation form; it never executes a real-world action.
- For unsupported or low-evidence questions, respond with what data is missing and what can be answered safely.

### 4.6 Reports

Purpose: create repeatable management summaries.

Report template:
- Title, reporting period, generated timestamp, filters, data freshness.
- Executive summary (3–5 bullets, evidence backed).
- KPI table with current value, comparison period, absolute/relative change.
- Key exceptions with links to records.
- Root-cause hypotheses, confidence/limitations, evidence references.
- Recommended follow-up checks.

Export: Markdown and CSV in MVP. PDF can be added after confirming requirements.

### 4.7 Approvals

Purpose: human review of proposed actions.

Recommendation card: type, affected warehouse/SKU/supplier/shipment, reason, evidence links, impact estimate (only if calculable), proposed owner, status, created by, created at.

Statuses: `DRAFT`, `PENDING_REVIEW`, `APPROVED`, `REJECTED`, `CANCELLED`. Approval means the demo workflow record was approved; it does not imply any change to operational systems.

Actions: submit for review, approve, reject, request revision, cancel. Each state transition is audited. Role permissions must be enforced in backend, not only hidden in frontend.

### 4.8 Admin

For demo MVP: seeded users/roles, knowledge source list, audit log, system health, model configuration status. Secrets must never be displayed. Admin page should label all environment/provider setup clearly.

## 5. Component inventory

- `AppShell`, `SidebarNav`, `Topbar`, `GlobalFilterBar`
- `KpiCard`, `KpiDelta`, `FreshnessLabel`, `SyntheticDataLabel`
- `TrendChart`, `BreakdownBarChart`, `StatusDonut`, `RiskBadge`
- `DataTable`, `FilterChips`, `EmptyState`, `ErrorState`, `LoadingSkeleton`
- `ShipmentTimeline`, `InventoryRiskTable`, `SupplierScorecard`
- `ChatThread`, `PromptComposer`, `ToolProgress`, `EvidencePanel`, `CitationChip`
- `RecommendationCard`, `ApprovalStatus`, `ApprovalTimeline`
- `ReportPreview`, `ExportMenu`, `AuditTable`

## 6. Interaction and states

Every page must define loading, empty, partial-data, error, and success states. Do not show fabricated values while data loads. When an LLM provider is unavailable, dashboards and non-AI analytics must remain usable. When a data source is missing, explain the missing source explicitly.

## 7. Responsive rules

- Desktop (>= 1280px): full sidebar, KPI cards in one row where practical, charts in two-column grid.
- Tablet (768–1279px): collapsible sidebar, KPI cards wrap, chart grid may become single column.
- Mobile (< 768px): compact top bar, single-column cards/charts, tables become horizontally scrollable or switch to record cards; chat composer remains accessible.

## 8. Accessibility and content style

- All controls have labels and visible focus states.
- Status uses text + icon, not color alone.
- Charts include textual summary or accessible data table.
- Avoid unexplained abbreviations. Provide tooltip/glossary for OTIF, OTD, fill rate, stock cover.
- Use Bahasa Indonesia as proposed default. Keep SKU, PO, OTIF, SQL, RAG, and common domain terminology when clarity improves.
- Display currency in IDR (e.g. `Rp 12.500.000`) and dates in `DD MMM YYYY`; store canonical timestamps consistently.

## 9. Proposed design tokens

These are implementation defaults, subject to design review:

```text
Typography: Inter or system sans-serif
Base font: 14–16px
Page background: #F6F7F9
Surface: #FFFFFF
Primary text: #172033
Secondary text: #667085
Border: #E5E7EB
Primary accent: #315EFB
Success: #18845B
Warning: #B7791F
Critical: #C43131
Neutral status: #667085
Radius: 10–14px
Spacing scale: 4 / 8 / 12 / 16 / 24 / 32px
```

## 10. UX non-negotiables

1. Every KPI can be explained and drilled down.
2. AI outputs show evidence and limitations in the same view.
3. Global filter context is visible and follows the user across analytical pages.
4. Demo/synthetic data is disclosed; no fake “live connection” indicators.
5. Approval is clearly a simulated review workflow.
6. Loading and errors never masquerade as zero values.
