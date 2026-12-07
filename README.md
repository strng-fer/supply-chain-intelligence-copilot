# Supply Chain Intelligence Copilot

> **Demo project | Synthetic Indonesian FMCG & logistics operations | Read-only AI analytics**

Supply Chain Intelligence Copilot adalah aplikasi web untuk membantu tim supply chain, procurement, warehouse, dan logistics memahami kondisi operasional melalui dashboard dan AI assistant. Sistem menggabungkan data operasional terstruktur (SQL) dengan dokumen SOP (RAG), lalu menghasilkan analisis, root cause hypothesis, dan rekomendasi yang dapat ditinjau manusia.

Semua perusahaan, supplier, customer, transaksi, KPI, dan dokumen operasional dalam paket demo ini adalah **data sintetis/fiktif**. Nama kota dan konteks geografis Indonesia dipakai agar skenarionya terasa realistis; data ini bukan data perusahaan nyata dan tidak boleh dipresentasikan sebagai data aktual.

## Dokumen utama

| Dokumen | Fungsi |
|---|---|
| [`START_HERE.md`](START_HERE.md) | Instruksi pertama untuk coding agent dan execution gate |
| [`docs/PRD.md`](docs/PRD.md) | Problem, pengguna, scope, user stories, acceptance criteria |
| [`docs/PRODUCT_DESIGN.md`](docs/PRODUCT_DESIGN.md) | Navigasi, halaman, komponen, UX, visual direction |
| [`docs/TECHNICAL_BLUEPRINT.md`](docs/TECHNICAL_BLUEPRINT.md) | Arsitektur, stack usulan, aliran data, API, database, AI workflow |
| [`docs/DATA_DICTIONARY.md`](docs/DATA_DICTIONARY.md) | Entitas, kolom, relasi, definisi KPI |
| [`docs/AGENT_ORCHESTRATION.md`](docs/AGENT_ORCHESTRATION.md) | Pembagian modul, subagent, dependensi, handoff |
| [`docs/EXECUTION_PROTOCOL.md`](docs/EXECUTION_PROTOCOL.md) | Wajib tanya spesifikasi sebelum coding; approval dan stop conditions |
| [`docs/SECURITY_PRIVACY.md`](docs/SECURITY_PRIVACY.md) | Guardrails SQL, RAG, data demo, approval, security |
| [`docs/ACCEPTANCE_TESTS.md`](docs/ACCEPTANCE_TESTS.md) | Definition of Done dan skenario pengujian |
| [`docs/ROADMAP.md`](docs/ROADMAP.md) | Urutan implementasi MVP sampai production-ready |
| [`docs/DEMO_SCENARIOS.md`](docs/DEMO_SCENARIOS.md) | Prompt demo dan perilaku Copilot yang diharapkan |
| [`docs/CONTRACTS.md`](docs/CONTRACTS.md) | Kontrak beku: schema, KPI views, filter, API, state machine, Copilot |
| [`docs/SETUP.md`](docs/SETUP.md) | Instalasi, akun demo, test, dan demo script |
| [`docs/ACCEPTANCE_RESULTS.md`](docs/ACCEPTANCE_RESULTS.md) | Hasil test aktual per acceptance ID |
| [`docs/KNOWN_LIMITATIONS.md`](docs/KNOWN_LIMITATIONS.md) | Keterbatasan dan hal yang belum diverifikasi |
| [`agents/`](agents/) | System instructions untuk orchestrator dan tiap spesialis |
| [`prompts/BOOTSTRAP_PROMPT.md`](prompts/BOOTSTRAP_PROMPT.md) | Prompt siap tempel ke AI coding agent |
| [`data/`](data/) | Dataset sintetis dan dokumen SOP demo |

## Prinsip produk

1. **Ask before build.** Agent wajib mengumpulkan semua keputusan spesifikasi yang masih terbuka dan meminta persetujuan eksplisit sebelum mengubah kode, membuat database, atau menjalankan instalasi yang mengubah project.
2. **No silent assumptions.** Semua asumsi yang belum dikonfirmasi harus ditulis di Specification Register. Asumsi tidak boleh dianggap sebagai keputusan user.
3. **Synthetic by default.** MVP berjalan dengan dataset sintetis yang dapat dibuat ulang secara deterministik.
4. **Read-only analytics.** Text-to-SQL hanya boleh menjalankan query `SELECT` terhadap tabel/view yang diizinkan. Tidak ada write ke ERP/WMS/TMS.
5. **Evidence-backed answers.** Jawaban AI harus menunjukkan periode, filter, query/tool, sumber data, dan dokumen rujukan yang relevan.
6. **Human approval.** Rekomendasi tindakan hanya berupa draft. Status approval disimulasikan di aplikasi; tidak ada tindakan operasional eksternal.
7. **Modular delivery.** Setelah spesifikasi disetujui, pekerjaan dibagi menjadi modul dengan kontrak yang jelas agar dapat dikerjakan subagents secara paralel.

## Quick start untuk dataset demo

Memerlukan Python 3.10+ dan tidak memerlukan package pihak ketiga.

```bash
python scripts/generate_demo_data.py --output data/generated --as-of 2026-12-06
```

Hilangkan `--as-of` untuk menggunakan tanggal lokal saat generator dijalankan. Hasilnya berupa CSV di `data/generated/`. Script tidak mengakses internet dan tidak menggunakan data pribadi.

## Status

The MVP is implemented on top of the approved [`SPECIFICATION_BASELINE.md`](SPECIFICATION_BASELINE.md), the frozen [`docs/CONTRACTS.md`](docs/CONTRACTS.md), and the [`DECISION_LOG.md`](DECISION_LOG.md).

- Backend: FastAPI + PostgreSQL/pgvector, KPI views, RBAC, reports, simulated approvals, audit, safe Text-to-SQL, RAG, bounded LangGraph Copilot.
- Frontend: Next.js dashboard (Overview, Inventory, Logistics, Procurement, Copilot, Reports, Approvals, Admin & Audit).
- Test results: [`docs/ACCEPTANCE_RESULTS.md`](docs/ACCEPTANCE_RESULTS.md). Setup and demo script: [`docs/SETUP.md`](docs/SETUP.md). Limits, including what was **not** verified (live LLM, Docker image builds): [`docs/KNOWN_LIMITATIONS.md`](docs/KNOWN_LIMITATIONS.md).

Quick start: double-click **`Start-Copilot.bat`** (opens http://127.0.0.1:3000, login `manager` / `manager-demo`). Stop with `Stop-Copilot.bat`.

Manual start (local processes):

```powershell
docker compose up -d db
cd backend; py -3.12 -m venv .venv; .\.venv\Scripts\pip install -r requirements.txt
.\.venv\Scripts\python -m app.db.migrate; .\.venv\Scripts\python -m app.db.seed; .\.venv\Scripts\python -m app.knowledge.index; cd ..
cd apps/web; npm ci; npm run build; cd ../..
.\scripts\dev_stack.ps1 start    # http://127.0.0.1:3000  (manager / manager-demo)
```
