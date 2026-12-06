# Known Limitations

## Not verified on this machine

- **Live LLM answers: NOT RUN.** The Ollama image download failed repeatedly on Docker Hub (`unexpected EOF`, TLS handshake timeouts), so `qwen2.5:3b` and `bge-m3` were never pulled. Every Copilot test ran against fake models. Against the real stack the Copilot currently returns `status: ai_unavailable`, with deterministic facts, SQL evidence and lexical SOP citations. No latency, answer-quality or citation-validity numbers exist for the real model, and the AI p95 < 60 s target is unmeasured.
- **Docker images: NOT RUN.** `backend/Dockerfile`, `apps/web/Dockerfile` and the full `docker-compose.yml` validate (`docker compose config`), but `docker compose build` failed with `DeadlineExceeded` and base images could not be pulled. Option A in `docs/SETUP.md` (local processes plus the db container) is the verified path.
- **Performance targets** (dashboard p95 < 3 s, analytics p95 < 2 s) were not load-tested. Single requests on the medium dataset return in well under a second locally; that is an observation, not a benchmark.

## Data

- The bundled dataset is harsh. In the 30 days to 06 Dec 2026, OTIF is about 22% and most suppliers score POOR, because the generator makes 134 of 215 delivered shipments late. The formulas match `docs/CONTRACTS.md`. The data was kept unchanged as agreed (DEC-012). A tuned generator would be a change request.
- The dataset has no cancelled shipments. Cancellation rules are proven with test fixtures only.
- Inventory risk, stock cover and inventory value are point-in-time at the dataset `as_of_date`. The date filter does not change them, and reports show `previous = N/A` for them.
- Forecasts are synthetic (`SYNTHETIC_BASELINE`), not a validated model.

## AI behaviour

- Routing is keyword-based (Indonesian + English) first. Unusual phrasing may get a `clarification` answer; the LLM router fallback only works when a model is up.
- RAG thresholds (term coverage 0.5, cosine 0.45) were tuned against a fake embedder and need calibration against `bge-m3`. Indonesian questions get partial term coverage against the English SOPs.
- The SOP conflict check is a deterministic heuristic: same unit, different numeric threshold, shared query term. It can miss conflicts that are worded differently.
- A 3B model on CPU will be slow (expect tens of seconds) and weaker at RCA synthesis. The optional OpenAI-compatible provider (`LLM_PROVIDER=openai_compat` + `LLM_API_KEY`) is off by default.

## Security and operations

- Demo-grade authentication: seeded users, HMAC-signed bearer token kept in `sessionStorage`, no refresh tokens, no SSO.
- `scic_reader` can technically `SET default_transaction_read_only = off`. Privileges still block all writes (tested), and the SQL guard rejects `SET`.
- No TLS, backups, monitoring or log retention (out of scope for a local MVP).
- The knowledge indexer does not deactivate documents whose source files were deleted.
- `GET /admin/system` lists migration files on disk; `scic_app` cannot read `schema_migrations`, so "applied" is not shown.

## Product scope (out of MVP by agreement)

Document upload, PDF/Excel export, what-if scenarios, forecasting models, multi-tenant, notifications, and any write-back to operational systems.
