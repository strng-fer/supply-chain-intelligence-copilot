# Known Limitations

## Not verified on this machine

- **Live LLM: RUN, works, but slower than the target.** Ollama 0.40.21 is installed natively (GitHub zip; Docker Hub was unreachable) with `qwen2.5:3b` and `bge-m3`, and all 31 SOP chunks have embeddings. Five demo questions through the real API on this i3 (no GPU), 2026-12-07: KPI 38 s, SOP 85 s, stockout 127 s, delay RCA 99 s, all `completed` with 0 invalid evidence/citation ids. The financial-loss question abstained in under a second. The **AI p95 < 60 s target is not met** on this hardware; the timeouts are raised in `.env` (LLM 150 s, Copilot deadline 180 s) so answers finish instead of falling back. A GPU, a faster CPU, or the optional OpenAI-compatible provider would be needed to meet 60 s.
- **AI summary wording can be imprecise.** In one live run the 3B model's summary called a SKU "berisiko tertinggi" when the deterministic facts list ranked it differently. The numbered **facts** (computed by code) are authoritative; the summary is a paraphrase. The model also ignores the length limits sometimes, so long replies are cut and only the completed fields are kept (noted under *Keterbatasan*).
- **Docker images: NOT RUN.** `backend/Dockerfile`, `apps/web/Dockerfile` and the full `docker-compose.yml` validate (`docker compose config`), but `docker compose build` failed with `DeadlineExceeded` and base images could not be pulled. `Start-Copilot.bat` (local processes plus the db container) is the verified path.
- **Performance targets** (dashboard p95 < 3 s, analytics p95 < 2 s) were not load-tested. Single requests on the medium dataset return in well under a second locally; that is an observation, not a benchmark.

## Data

- The bundled dataset is synthetic and tuned for realistic healthy FMCG operations with localized exceptions (superseding DEC-012 per DEC-031): in the 30 days to 06 Dec 2026, OTIF is ~86.6%, fill rate is ~96.7%, supplier scorecard splits into 5 GOOD / 3 WATCH / 2 POOR, and 13 of 140 SKU-locations show 7-day stockout risk (3 CRITICAL, 10 AT_RISK). All records remain fictional synthetic demo data, not actual company performance or an industry benchmark.
- The dataset has no cancelled shipments. Cancellation rules are proven with test fixtures only.
- Inventory risk, stock cover and inventory value are point-in-time at the dataset `as_of_date`. The date filter does not change them, and reports show `previous = N/A` for them.
- Forecasts are synthetic (`SYNTHETIC_BASELINE`), not a validated model.

## AI behaviour

- Routing is keyword-based (Indonesian + English) first. Unusual phrasing may get a `clarification` answer; the LLM router fallback only works when a model is up.
- RAG thresholds (term coverage 0.5, cosine 0.45) were tuned against a fake embedder; `bge-m3` is now live but the thresholds have not been recalibrated. Indonesian questions get partial term coverage against the English SOPs.
- The SOP conflict check is a deterministic heuristic: same unit, different numeric threshold, shared query term. It can miss conflicts that are worded differently.
- A 3B model on CPU is slow (38–127 s per answer measured here) and weaker at RCA synthesis. The optional OpenAI-compatible provider (`LLM_PROVIDER=openai_compat` + `LLM_API_KEY`) is off by default.

## Security and operations

- Demo-grade authentication: seeded users, HMAC-signed bearer token kept in `sessionStorage`, no refresh tokens, no SSO.
- `scic_reader` can technically `SET default_transaction_read_only = off`. Privileges still block all writes (tested), and the SQL guard rejects `SET`.
- No TLS, backups, monitoring or log retention (out of scope for a local MVP).
- The knowledge indexer does not deactivate documents whose source files were deleted.
- `GET /admin/system` lists migration files on disk; `scic_app` cannot read `schema_migrations`, so "applied" is not shown.

## Product scope (out of MVP by agreement)

Document upload, Excel export, what-if scenarios, forecasting models, multi-tenant, notifications, and any write-back to operational systems.
