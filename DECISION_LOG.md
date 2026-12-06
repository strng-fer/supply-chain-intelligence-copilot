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
