# Decision Log

Record material technical/product decisions. Never silently change an approved requirement.

| ID | Date | Decision | Context/options | Chosen option | Approved by | Impact / follow-up |
|---|---|---|---|---|---|---|
| DEC-001 | 2026-12-06 | Stack | Baseline proposal | Next.js + FastAPI + Postgres/pgvector + LangGraph + Ollama + Compose | User | — |
| DEC-002 | 2026-12-06 | Roles | PRD had 3 roles, security doc 4 | ADMIN, MANAGER, ANALYST, VIEWER | User (B2) | — |
| DEC-003 | 2026-12-06 | Ollama placement | Baseline: native Windows install. `winget install Ollama.Ollama` timed out after 15 min | Run `ollama/ollama` as an optional Docker Compose service (profile `ai`); `LLM_BASE_URL` stays configurable so a native install also works | Orchestrator (non-material: same runtime/model) | CPU-only inside Docker Desktop VM (8 GB) |
| DEC-004 | 2026-12-06 | Supplier score bands | Baseline said "thresholds from the supplier SOP", but the SOP defines none | GOOD: OTD ≥ 90% and in-full ≥ 95%; WATCH: OTD ≥ 75% and in-full ≥ 85%; else POOR; N/A when no eligible lines. Documented in `docs/CONTRACTS.md` | Orchestrator (non-material, configurable) | Shown as prioritization aid, not a vendor rating |
| DEC-005 | 2026-12-06 | Duplicate bootstrap prompt | Root and `prompts/` copies identical (hash match) | Keep `prompts/BOOTSTRAP_PROMPT.md`, remove root copy | User (H2) | README already links the `prompts/` copy |
| DEC-006 | 2026-12-06 | Analytics time anchor | Dataset is static with `as_of_date` 2026-12-06 | "Today" for KPI/risk calculations = dataset `as_of_date` from `ops.dataset_metadata`, not wall clock | Orchestrator (non-material) | Keeps demo reproducible |
| DEC-007 | 2026-12-06 | Auth token | Seeded users | HMAC-signed bearer token (itsdangerous), bcrypt-free PBKDF2 password hashes from stdlib | Orchestrator (non-material) | Demo-only |
| DEC-008 | 2026-12-06 | Migrations | Blueprint suggested Alembic | Ordered plain-SQL files applied by `app/db/migrate.py` with checksums in `public.schema_migrations`; applied files are immutable | Orchestrator (non-material) | New view → new migration with explicit reader GRANT |
| DEC-009 | 2026-12-06 | Cancellation semantics | Contract said line/shipment status | `is_cancelled` also true when the parent header (sales order / PO) is CANCELLED | Orchestrator (non-material, stricter) | — |
| DEC-010 | 2026-12-06 | Scorecard details | Contract left rounding/aggregates open | `po_count` = distinct POs with eligible lines; `avg_delay_days` over eligible lines; pct 0–100 rounded to 2 dp, band from unrounded values; stock cover rounded 2 dp | Orchestrator (non-material) | — |
| DEC-011 | 2026-12-06 | Local DB port | Host 5432 used by native PostgreSQL 17 | Compose port `${SCIC_DB_PORT:-5432}`; this machine uses 55432 via `.env`; URLs use 127.0.0.1 (localhost/::1 hangs here) | Orchestrator (non-material) | — |
| DEC-012 | 2026-12-06 | Harsh demo KPIs | Bundled data: 134/215 delivered shipments late, OTIF 26%, all suppliers POOR | Keep data unchanged (approved E1/E2); disclose in Known Limitations; regenerating with a tuned generator is a future change request | User-approved scope (data unchanged) | Demo narrative must not hide this |
| DEC-013 | 2026-12-06 | Lexical search config | — | `knowledge.chunks.tsv` uses `'simple'` config (mixed ID/EN text) | Orchestrator (non-material) | Query with `plainto_tsquery('simple', …)` |
| DEC-014 | 2026-12-06 | Trend source | `v_daily_kpi_trend` has no category column | Overview/logistics trends aggregate `v_shipment_performance` with the same predicates so the category filter works | Orchestrator (non-material) | View kept for SQL tool |
| DEC-015 | 2026-12-06 | Count KPIs with empty population | — | `delayed_shipments` etc. → `na` when population is 0 | Orchestrator (non-material) | Consistent with "never fake 0" |
| DEC-016 | 2026-12-06 | Report point-in-time KPIs | Views hold only AS_OF risk | `stockout_risk_count`, `inventory_value_idr` in reports have `previous = null` with a note | Orchestrator (non-material) | — |
| DEC-017 | 2026-12-06 | API test DB | `scic_test` is rewritten by KPI fixtures | API tests use `scic_test_api` | Orchestrator (non-material) | — |
| DEC-018 | 2026-12-06 | SQL guard strictness | — | Node-type allowlist (unknown syntax rejected), basic cast targets only, wall-clock functions rejected in favour of `analytics.as_of_date()`, column allowlist hardcoded from migration 004 with a drift test | Orchestrator (non-material) | — |
| DEC-019 | 2026-12-06 | RAG scoring | — | Reciprocal-rank fusion for ordering; `score` = max(cosine, query-term coverage); sufficiency gate coverage ≥ 0.5 or cosine ≥ 0.45; abstain floor 0.3 / 0.4 | Orchestrator (non-material) | Thresholds need calibration once bge-m3 is live |
| DEC-020 | 2026-12-06 | Router | Contract allowed LLM routing | Deterministic keyword rules first; LLM routing only when rules are inconclusive and the model is up; otherwise `clarification` | Orchestrator (non-material) | Keeps CPU latency low |
| DEC-021 | 2026-12-06 | SOP conflict rule (RAG-004) | — | Two documents sharing a query term with the same unit but different numeric thresholds → limitation "Sumber SOP bertentangan" with both citations | Orchestrator (non-material) | Deterministic and tested |
| DEC-022 | 2026-12-06 | Causal phrasing | — | `check` rewrites "disebabkan oleh / caused by …" hypotheses to "kemungkinan terkait dengan …" and adds a limitation | Orchestrator (non-material) | — |
| DEC-023 | 2026-12-06 | Ollama setup | Background pulls were killed between turns | `scripts/setup_ollama.ps1` (idempotent, retries) run as a detached process | Orchestrator (non-material) | — |
| DEC-024 | 2026-12-07 | Frontend state | — | Global filters, page, sort and page-specific params live in the URL (shareable, survive reload); bearer token in `sessionStorage` (demo-grade) | Orchestrator (non-material) | — |
| DEC-025 | 2026-12-07 | Audit UI access | Contract: audit MANAGER+, admin pages ADMIN | Sidebar "Admin & Audit" visible to MANAGER+; managers see only the Audit tab; backend still enforces roles | Orchestrator (non-material) | Needed for demo step 10 |
| DEC-026 | 2026-12-07 | Frontend implementation | Sub-agent runs aborted three times | Orchestrator wrote the frontend directly, serially | Orchestrator (non-material) | — |
| DEC-027 | 2026-12-07 | Container packaging | Docker Hub unreachable (EOF / TLS timeouts) | Dockerfiles + full compose written and validated with `docker compose config`; builds NOT RUN; local-process path documented and verified | Orchestrator (non-material) | Re-run `docker compose up -d --build` when network allows |
| DEC-028 | 2026-12-07 | Ollama placement (revises DEC-003) | Docker Hub image pull kept failing; GitHub reachable at ~10 MB/s | Native Ollama 0.40.21 from the GitHub release zip in `%LOCALAPPDATA%\Programs\Ollama`, loopback only; models pulled from registry.ollama.ai | Orchestrator (non-material: same runtime and models as the baseline) | — |
| DEC-029 | 2026-12-07 | CPU tuning for the Copilot | Live run: every answer hit the 45 s timeout and fell back | Prompt budget knobs (`COPILOT_PROMPT_ROWS/DOCS/DOC_CHARS`), `keep_alive`, LLM timeout 150 s, deadline 180 s; retry only when it fits the deadline; salvage complete fields from replies cut by the token limit | Orchestrator | The baseline target AI p95 < 60 s is **not met** on this hardware; documented, not silently changed |
| DEC-030 | 2026-12-07 | One-click start | User asked for "ready to use" | `Start-Copilot.bat` / `Stop-Copilot.bat` wrap `scripts/start_all.ps1` / `stop_all.ps1` | Orchestrator (non-material) | — |
| DEC-031 | 2026-12-07 | Tuned realistic demo data (supersedes DEC-012) | Previous dataset produced ~22.5% OTIF, 10/10 POOR suppliers, and 82/140 stockout-risk SKU-locations | Tuned `scripts/generate_demo_data.py` and regenerated `data/generated/` (`as_of_date` 2026-12-06, `seed` 42, 300 shipments): ~86.6% OTIF, ~96.7% fill rate, 5 GOOD / 3 WATCH / 2 POOR suppliers, and 13/140 SKU-locations at stockout risk (3 CRITICAL, 10 AT_RISK) | User ("perbaiki data yang digenerate...") | Demo KPIs reflect healthy Indonesian FMCG operations with localized exceptions |

## Change request template

```markdown
### Change ID
Requested by / date:
Current approved behavior:
Proposed change:
Reason / evidence:
Scope and architecture impact:
Data migration impact:
Security/performance impact:
Alternatives:
Approval status:
```
