# Setup & Demo Guide

All data is synthetic. Nothing in this app connects to a real ERP, WMS, TMS, supplier, carrier or messaging system.

## Quickest start (this machine is already set up)

Double-click **`Start-Copilot.bat`** in the project folder. It starts Docker Desktop if needed, the database, the AI model (Ollama), the API and the web app, then opens http://127.0.0.1:3000. Log in as `manager` / `manager-demo`. **`Stop-Copilot.bat`** stops everything except the database, which keeps its data. `Start-Copilot.bat -ResetData` reloads the synthetic dataset.

The Copilot takes roughly 40–130 seconds per answer on this CPU. Dashboards respond immediately.

## Installing on another machine

## Prerequisites

- Docker Desktop (running), Python 3.12, Node.js ≥ 22.12, ~10 GB free disk.
- Optional for the Copilot: Ollama with `qwen2.5:3b` (chat) and `bge-m3` (embeddings). Without it, dashboards work fully and the Copilot answers with deterministic data facts (`status: ai_unavailable`).

## Option A: local processes (verified on the development machine)

```powershell
# 1. Config
Copy-Item .env.example .env          # edit ports/passwords if needed
# If host port 5432 is taken (e.g. a native PostgreSQL), set SCIC_DB_PORT=55432 in .env
# and change the three DATABASE_* URLs to 127.0.0.1:55432. Use 127.0.0.1, not localhost.

# 2. Database
docker compose up -d db

# 3. Backend
cd backend
py -3.12 -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
.\.venv\Scripts\python -m app.db.migrate
.\.venv\Scripts\python -m app.db.seed --data-dir ../data/generated
.\.venv\Scripts\python -m app.knowledge.index      # lexical index; adds embeddings when bge-m3 is reachable
cd ..

# 4. Frontend
cd apps/web
npm ci
$env:NEXT_TELEMETRY_DISABLED = "1"; npm run build
cd ../..

# 5. Run API (8000) + web (3000) in the background
.\scripts\dev_stack.ps1 start        # .\scripts\dev_stack.ps1 stop to stop
```

Open http://127.0.0.1:3000 and sign in with a demo account.

## Option B: full Docker Compose

```powershell
docker compose up -d --build                 # db + api + web
docker compose --profile ai up -d --build    # + Ollama (CPU)
docker compose exec ollama ollama pull qwen2.5:3b
docker compose exec ollama ollama pull bge-m3
docker compose restart api                   # re-indexes SOPs with embeddings
```

The API container migrates, seeds and indexes on start. Status: **NOT RUN**. The Dockerfiles and compose file are written and `docker compose config` validates, but image builds could not be executed because Docker Hub was unreachable from the development machine (TLS handshake timeouts). See `docs/KNOWN_LIMITATIONS.md`.

## Ollama without Compose

Recommended on Windows: download `ollama-windows-amd64.zip` from the [Ollama GitHub releases](https://github.com/ollama/ollama/releases), extract it to `%LOCALAPPDATA%\Programs\Ollama`, then run `ollama pull qwen2.5:3b` and `ollama pull bge-m3`. `Start-Copilot.bat` starts `ollama serve` from that folder on 127.0.0.1:11434. After the models are pulled, run `python -m app.knowledge.index` from `backend/` once to add embeddings.

On CPU-only machines, keep the tuning lines from `.env.example` (`LLM_TIMEOUT_SECONDS=150`, `COPILOT_DEADLINE_SECONDS=180`, smaller `COPILOT_PROMPT_*`), or answers fall back to data-only summaries.

`scripts/setup_ollama.ps1` is an alternative that runs Ollama as a Docker container. It depends on Docker Hub, which was unreachable during development.

## Demo accounts (development only)

| User | Password | Role | Can |
|---|---|---|---|
| `viewer` | `viewer-demo` | VIEWER | Read dashboards and recommendations |
| `analyst` | `analyst-demo` | ANALYST | + Copilot, reports, create/submit drafts |
| `manager` | `manager-demo` | MANAGER | + approve/reject/request revision, audit log |
| `admin` | `admin-demo` | ADMIN | + users, knowledge sources, system health |

Demo logins are refused unless `APP_ENV=development`. Outside development `APP_SECRET_KEY` must be set or the API refuses to start.

## Tests

```powershell
cd backend;  .\.venv\Scripts\python -m pytest -q          # needs the db container
cd apps/web; npm run typecheck; npm run lint; npm run test -- --run
cd apps/web; npx playwright install chromium; npx playwright test   # needs dev_stack running
python scripts/validate_demo_data.py --input data/generated
```

Regenerate the dataset (deterministic): `python scripts/generate_demo_data.py --output data/generated --as-of 2026-12-06 --seed 42`, then re-run the seed.

## Demo script (≈10 minutes)

1. **Overview**: point at the "Data demo sintetis" badge and "Data per 06 Des 2026". Explain that every number comes from SQL views.
2. Set **Region = Jawa**. KPIs, charts and tables all change together; open Inventory/Logistics and the filter stays.
3. **Inventory**: sort by status (Kritis first), open a critical SKU. Show 30-day history, 14-day forecast, and which inbound PO lines count as confirmed within 7 days.
4. **Copilot** (analyst): "SKU mana yang paling berisiko stockout dalam 7 hari ke depan?" Show *Temuan dari data*, expand **Lihat SQL**, show the evidence rows.
5. Ask "Bagaimana aturan menghitung stock cover dan kapan SKU harus dieskalasi?" and show the SOP citation `[D1]` with section and snippet.
6. **Logistics**: tick "Hanya terlambat", open a shipment and walk the event timeline. A scan gap is labelled a data gap, not a cause.
7. Copilot: "Mengapa shipment terlambat meningkat? Bandingkan carrier, warehouse asal, dan wilayah tujuan." Facts and hypotheses are separate, and limitations are listed.
8. Copilot: "Berapa nilai kerugian finansial aktual akibat semua shipment terlambat?" The Copilot abstains and explains which data is missing.
9. **Reports**: "Buat weekly report", show the comparison period and N/A handling, then Export MD/CSV (both carry the disclaimer).
10. **Approvals**: create a draft from a Copilot recommendation (or the API), submit as analyst, approve as manager. The notice says it was approved in the demo workflow and no external action was taken. Show **Admin & Audit → Audit log**.
