# Business Case: Supply Chain Intelligence Copilot

> Demo context: **Nusantara Distribusi Pangan (NDP)**, a fictional FMCG distributor serving modern trade, minimarkets, wholesalers and traditional shops from seven warehouses in Indonesia. All data is synthetic. Nothing below describes a real company.

## 1. The business problem

A distributor earns its margin by having the right stock in the right warehouse and delivering it to customers on the promised day, in full. Three questions decide whether that happens each week:

1. **Which products will run out before the next delivery arrives?** A stockout means lost sales today and a customer who may switch supplier tomorrow.
2. **Why are deliveries late, and where?** Late or short deliveries break service agreements with modern-trade chains and damage the relationship with every small shop on the route.
3. **Which suppliers are letting us down?** A supplier that delivers late or short pushes the problem straight into our own warehouses.

The information to answer these questions usually exists, but it is spread across systems and spreadsheets: stock snapshots from the warehouse, purchase orders from procurement, shipment events from carriers, forecasts from planning. In practice this causes four problems.

| Problem | What it looks like day to day | Business consequence |
|---|---|---|
| **Slow answers** | An analyst spends the morning joining exports before anyone can say which SKUs are at risk. | Decisions are made late or on gut feeling; urgent replenishment arrives after the shelf is empty. |
| **Numbers people don't trust** | Logistics and sales report different OTIF figures because they count cancelled or overdue orders differently. | Meetings argue about the number instead of the action. |
| **Dashboards say *what*, not *why*** | A chart shows OTIF dropped. The follow-up question, "why, and what should we do?", needs another round of manual analysis. | Root-cause work is shallow or skipped; the same delays repeat. |
| **Procedures live in documents nobody reads** | The SOP says when to escalate a delay or a stock risk, but it is a PDF in a shared folder. | Escalation is inconsistent and depends on who is on shift. |

Generic AI chatbots do not fix this. They invent numbers, cite policies that don't exist, and cannot be trusted near operational data. A distributor needs answers that are **fast, consistent, explainable and safe**.

## 2. Who has the problem

| Role | Their question | What they need |
|---|---|---|
| Supply Chain Manager (primary user) | "What is the biggest risk this week?" | One page of exceptions, with the reason behind each number |
| Inventory Planner | "Which SKU runs out in the next 7 days?" | Projected stock against safety stock, including confirmed inbound |
| Logistics Manager | "Which carrier, warehouse or region is late?" | Delay patterns and shipment timelines, without blaming on a hunch |
| Procurement Manager | "Which supplier is late or short?" | On-time and in-full measured separately, on the same rules every time |
| Operations Analyst | "Can I send the weekly report?" | A report generated from the same numbers as the dashboard |

## 3. The solution

An operations console with an AI copilot that is **only allowed to explain numbers the system has already calculated**.

1. **One set of KPI definitions.** OTIF, fill rate, delay rate, supplier OTD/in-full, stock cover, 7-day projected stock and inventory value are calculated once, in SQL views. The dashboard, the weekly report and the Copilot all read the same views. A filter on "Jawa, last 30 days" means the same thing on every screen.
2. **Exception-first dashboards.** Overview, Inventory, Logistics and Procurement pages open on what needs attention: SKUs below safety stock, the latest deliveries, the weakest suppliers. Every KPI card links to the records behind it.
3. **A Copilot that answers with evidence.** Users ask in plain Indonesian, for example "Mengapa shipment terlambat meningkat?". The Copilot:
   - runs approved, read-only queries and shows the SQL and the rows it used;
   - retrieves the relevant SOP section and cites it;
   - separates **facts** (computed by code) from **hypotheses** (possible explanations, labelled with confidence) and lists its **limitations**;
   - declines when the data cannot answer, such as "what was the actual financial loss?", instead of guessing.
4. **Weekly report in one click.** Executive summary, KPI table with an explicit comparison period, top exceptions and follow-ups, exportable to Markdown/CSV.
5. **Human approval, not automation.** The Copilot can suggest a reorder review, a supplier escalation or a delivery investigation. A person turns it into a draft, an analyst submits it, and a manager approves or rejects it, with a full audit trail. **Nothing is sent to an ERP, carrier or supplier.** The approval is a decision record.

## 4. Why this design (key points)

- **Numbers are never produced by the AI.** KPI values come from deterministic SQL. The language model only phrases and connects them, so an answer cannot quietly change a number.
- **Every claim is traceable.** Each fact links to a query; each SOP reference links to a retrieved document section. Anything the model cites that doesn't exist is dropped before the user sees it.
- **Correlation is not presented as cause.** Patterns such as "carrier X is late more often" are labelled as associations. A missing scan event is reported as a data gap, not as proof of where the delay happened.
- **Safe by construction.** The AI's SQL runs under a database role that can only read seven reporting views. The query validator rejects writes, multiple statements, system tables and unsafe functions before anything runs.
- **People stay accountable.** Recommendations are drafts; only a manager can approve; every transition is audited.
- **Works offline and keeps working without AI.** The model runs locally (no data leaves the machine). If the model is down, dashboards and reports still work and the Copilot falls back to data-only answers.

## 5. Expected value (hypotheses to validate)

These are the outcomes the product is designed for. They are **hypotheses**: the demo uses synthetic data, so it cannot prove them.

| Hypothesis | How it would be measured in a real pilot |
|---|---|
| Weekly reporting takes minutes instead of hours | Time from "period closed" to "report sent" |
| Fewer disputes about KPI values | Number of KPI reconciliation requests per month |
| Stock risks are seen earlier | Share of stockouts that were flagged ≥ 3 days before they happened |
| Delay investigations are more consistent | Share of late-delivery escalations that follow the SOP checklist |
| Supplier reviews are based on the same rules | Supplier reviews using the shared scorecard vs ad-hoc spreadsheets |

## 6. Scope

**In the MVP:** the eight screens, global filters, the evidence-based Copilot, the weekly report, simulated approvals, audit log, four demo roles.

**Deliberately out of scope:** live ERP/WMS/TMS connections; creating purchase orders, moving stock, booking transport or messaging suppliers; autonomous decisions; document upload; demand-forecasting models; multi-company SaaS.

## 7. Risks and how the product handles them

| Risk | Mitigation in the product |
|---|---|
| AI invents a cause or a number | Facts are computed by code; hypotheses are labelled; unknown evidence references are removed; the Copilot abstains when evidence is missing |
| AI runs a harmful query | Read-only role, allowlisted views, query validator, row and time limits, audit of every query |
| A document tries to manipulate the AI ("ignore previous instructions…") | Retrieved text is treated as data; tested with an injected SOP |
| Users mistake the demo for real performance | "Data demo sintetis" label on every page and in every export |
| Local AI is slow on a laptop | Dashboards never wait for the AI; the Copilot shows progress and still returns data-only answers on timeout |

## 8. What the demo shows

The synthetic dataset is deliberately stressed: in the 30 days to 06 Dec 2026, OTIF is about 22%, 82 of 140 SKU-warehouse pairs are below safety stock within 7 days, and most suppliers score POOR. That makes every screen have something to investigate. It is a property of the generated data, not a finding about any real business.
