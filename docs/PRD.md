# Product Requirements Document (PRD)

**Product:** Supply Chain Intelligence Copilot  
**Version:** 0.1 — proposed baseline  
**Product type:** Enterprise-style demo application  
**Data policy:** 100% synthetic/fictitious operational data  
**Primary market context:** Indonesian FMCG distribution and logistics

## 1. Product summary

Supply Chain Intelligence Copilot adalah aplikasi analitik operasional yang menyatukan dashboard KPI, eksplorasi data berbasis SQL, pencarian SOP berbasis RAG, dan AI-assisted root cause analysis. Pengguna dapat memahami kondisi inventory, procurement, supplier, warehouse, shipment, dan service level tanpa harus menggabungkan banyak spreadsheet secara manual.

Produk ini adalah demonstrator AI Engineer. Ia harus menunjukkan integrasi yang masuk akal antara data engineering, analytics, LLM, RAG, tool calling, controlled Text-to-SQL, agent orchestration, dan human-in-the-loop.

## 2. Problem statement

Pada organisasi FMCG/distributor, informasi persediaan, pembelian, supplier, penjualan, dan pengiriman sering berada di sistem atau file berbeda. Tim membutuhkan waktu untuk menggabungkan data, menemukan penyebab keterlambatan, melihat risiko stockout, dan membuat laporan berkala. Dashboard tradisional dapat menampilkan angka tetapi tidak selalu menjawab pertanyaan lanjutan seperti “mengapa KPI berubah?” atau “apa tindakan yang sebaiknya diprioritaskan?”.

Copilot menyediakan satu antarmuka untuk melihat KPI, bertanya dengan bahasa natural, memeriksa bukti dari database dan SOP, lalu menyusun rekomendasi yang dapat ditinjau manusia.

## 3. Target users & personas

| Persona | Tujuan | Pertanyaan utama | Akses yang disarankan |
|---|---|---|---|
| Supply Chain Manager | Memantau service level, inventory, dan risiko lintas wilayah | Apa risiko supply chain terbesar minggu ini? | Dashboard, AI copilot, report |
| Logistics Manager | Mengurangi keterlambatan dan memahami performa carrier | Rute/warehouse mana paling sering terlambat? | Logistics, shipment drilldown, RCA |
| Inventory Planner | Menjaga ketersediaan dan menghindari overstock | SKU mana berisiko stockout dalam 7 hari? | Inventory, forecast, AI copilot |
| Procurement/Supplier Manager | Memantau PO dan supplier | Supplier mana yang sering terlambat atau short-deliver? | Procurement, supplier scorecard |
| Operations Analyst | Melakukan eksplorasi dan membuat laporan | Tampilkan tren OTIF per region bulan ini | Analytics, SQL evidence, reports |
| Administrator | Mengelola akses, dokumen, dan konfigurasi | Siapa dapat mengakses dokumen dan data apa? | Admin, audit, approval |

## 4. Goals and measurable outcomes

### Product goals

1. Menyatukan KPI operasional inti pada satu dashboard.
2. Memungkinkan pengguna bertanya dalam bahasa natural dan memperoleh jawaban yang ditopang data.
3. Menggabungkan SQL data evidence dan SOP/document evidence dalam satu analisis.
4. Menyediakan RCA berbasis bukti dengan pemisahan antara fakta, hipotesis, dan rekomendasi.
5. Menghasilkan laporan mingguan yang dapat diekspor.
6. Menunjukkan alur approval tanpa menjalankan tindakan operasional eksternal.

### Demo success criteria

- Dashboard overview menampilkan KPI dari synthetic database, bukan angka hard-coded.
- Setiap KPI memiliki definisi, periode, filter, dan sumber perhitungan yang terdokumentasi.
- Pertanyaan Text-to-SQL sederhana dapat menghasilkan query read-only yang divalidasi dan hasilnya dapat ditelusuri.
- RAG dapat menjawab pertanyaan SOP dengan citation ke dokumen dan bagian yang relevan.
- Pertanyaan gabungan (data + SOP) dapat menjalankan workflow multi-step dan memisahkan temuan faktual dari hipotesis.
- Pengguna dapat membuat draft rekomendasi dan mengirimkannya ke approval queue simulasi.
- Tidak ada SQL mutasi atau koneksi write ke ERP/WMS/TMS.
- Dataset dapat di-regenerate dengan seed yang sama dan menghasilkan data konsisten.

## 5. Scope

### MVP — must have

- Web dashboard desktop-first, responsive untuk tablet/mobile.
- Authentication sederhana dan role-based access (minimal Admin, Manager, Analyst); mode demo boleh menyediakan seeded users.
- Overview dashboard: OTIF, fill rate, inventory value, stockout risk, supplier OTD, delayed shipments.
- Filter global: date range, region, warehouse, product category.
- Inventory page: stock on hand, reserved, inbound, days/stock cover, risk status, SKU/warehouse drilldown.
- Logistics page: shipment status, on-time vs delayed, carrier performance, route/region drilldown.
- Procurement & Supplier page: PO status, supplier OTD/OTIF, lead-time variance, short receipt.
- AI Copilot: natural-language question, tool routing, SQL analytics, RAG search, evidence/citations.
- Controlled Text-to-SQL with read-only database role, table allowlist, row limit, timeout, and query preview/log.
- RAG over seeded SOP Markdown documents; document source and chunk references shown to user.
- RCA response format: issue, observed facts, likely contributors, evidence, confidence/limitations, recommended next steps.
- Weekly report generation and CSV/Markdown export.
- Recommendation draft + approval queue simulation with audit trail.
- Synthetic Indonesia dataset and documented data generator.
- Unit, integration, security, and end-to-end tests for core paths.

### Phase 2 — should have / optional after MVP

- Upload PDF/DOCX/XLSX knowledge files, document versioning, and re-indexing.
- Forecasting model evaluation and alert thresholds configurable by warehouse/SKU.
- Natural-language report scheduling.
- Multi-tenant organization support.
- SSO/OIDC, fine-grained permissions, and enterprise audit integration.
- Connectors to ERP/WMS/TMS or object storage, initially read-only.
- Email/Slack/Teams notification integrations.
- Scenario simulation with editable assumptions (e.g. supplier lead-time delay).

### Explicitly out of scope for MVP

- Live integration to a real ERP, WMS, TMS, carrier, supplier, bank, or government service.
- Executing purchase orders, changing inventory, booking transport, or sending messages externally.
- Autonomous procurement or replenishment decisions.
- Claiming synthetic outputs represent actual company performance.
- Training a custom foundation model.
- Unrestricted SQL, shell, Python, or arbitrary code execution initiated by the LLM.
- Production-grade demand forecasting claims without a validated historical dataset and evaluation.

## 6. Core user journeys

### Journey A — daily health check

1. Manager opens Overview.
2. Sets date range and selects region/warehouse.
3. Reviews KPI cards and trend charts.
4. Opens delayed shipment or stockout-risk detail.
5. Asks Copilot for a concise explanation of the most material movement.
6. Reviews database evidence and the suggested follow-up.

### Journey B — stockout risk investigation

1. Inventory planner opens Inventory Risk.
2. Filters risk horizon to 7 days.
3. Selects an SKU/warehouse pair.
4. Copilot checks latest stock snapshot, expected inbound PO, and forecast demand.
5. Copilot calculates projected available stock and identifies the first risk date.
6. Copilot retrieves relevant replenishment SOP guidance.
7. User creates a draft recommendation for review; no PO is created.

### Journey C — late delivery RCA

1. Logistics manager opens Logistics and selects delayed shipments.
2. Copilot compares on-time performance by carrier, warehouse, region, and event history.
3. RAG retrieves the delivery escalation SOP.
4. Agent reports observed patterns, evidence, uncertainty, and suggested investigation.
5. Manager saves the report or sends a recommendation to approval queue.

### Journey D — weekly report

1. Analyst selects weekly reporting period and filters.
2. Copilot collects standard KPI aggregates and important exceptions.
3. Report agent prepares executive summary, KPI table, exceptions, and recommended checks.
4. Analyst edits/exports the report to Markdown or CSV.

## 7. Functional requirements

| ID | Requirement | Priority | Acceptance summary |
|---|---|---|---|
| FR-001 | Global filter context | Must | Semua halaman analitik memakai filter date, region, warehouse, category yang sama dan terlihat |
| FR-002 | KPI overview | Must | KPI berasal dari query/service; definisi dan periodenya tersedia |
| FR-003 | Drilldown | Must | Klik KPI/chart membuka daftar record yang mendasari metrik |
| FR-004 | Inventory risk | Must | Menghitung projected stock vs demand dan memberi status risiko |
| FR-005 | Shipment analytics | Must | Menampilkan status, delay, carrier, event timeline |
| FR-006 | Supplier analytics | Must | Menampilkan OTD, in-full, lead-time variance, PO status |
| FR-007 | NLQ routing | Must | Mengklasifikasikan pertanyaan ke analytics, RAG, atau hybrid |
| FR-008 | Safe Text-to-SQL | Must | Hanya SELECT pada allowlist; query preview, parameterization, row/time limit |
| FR-009 | RAG citations | Must | Jawaban SOP menampilkan nama dokumen dan section/chunk |
| FR-010 | Evidence-grounded RCA | Must | Fakta, hipotesis, dan rekomendasi ditampilkan terpisah |
| FR-011 | Report generation | Must | Laporan weekly dapat diekspor |
| FR-012 | Approval simulation | Must | Draft, pending, approved/rejected, audit record; tanpa external side effects |
| FR-013 | Audit logging | Must | Simpan user, request, tools, query hash, document IDs, approval state |
| FR-014 | Dataset generation | Must | Seeded synthetic data generator berjalan offline |
| FR-015 | Document upload | Should | Upload file dan indexing; seeded Markdown cukup untuk MVP |
| FR-016 | Scenario simulation | Could | Ubah asumsi lead time/demand tanpa menulis ke operational tables |

## 8. Non-functional requirements

- **Correctness:** Perhitungan KPI berada di backend/SQL, bukan dihitung bebas oleh LLM.
- **Traceability:** Setiap insight dapat ditelusuri ke filter, waktu, data record/query, atau dokumen.
- **Security:** Least privilege, safe SQL, role-based access, secret via environment variables.
- **Privacy:** Semua data default adalah sintetis; jangan memasukkan PII atau data perusahaan nyata ke demo.
- **Reliability:** Kegagalan LLM tidak boleh merusak dashboard non-AI.
- **Performance target (proposed):** halaman dashboard p95 < 3 detik pada dataset demo; query analytics p95 < 2 detik; AI answer p95 < 30 detik pada local model yang memadai. Target perlu dikonfirmasi pada discovery.
- **Maintainability:** modular backend, typed schemas, migrations, testable agent graph, structured logs.
- **Portability:** local development menggunakan Docker Compose; model provider dapat diganti lewat konfigurasi.
- **Accessibility:** keyboard navigable, label form, color is not sole indicator, readable contrast.

## 9. KPI definitions — proposed baseline

Definisi final harus dikonfirmasi pada specification discovery. Rumus yang disarankan:

- **OTIF:** jumlah shipment due pada periode filter yang delivered paling lambat pada promised date dan seluruh ordered quantity diterima ÷ total shipment yang promised date-nya masuk periode × 100%. Shipment cancelled dikecualikan; pending/overdue tetap masuk denominator bila sudah due.
- **Fill rate:** total quantity delivered ÷ total quantity ordered untuk order cohort yang dipilih × 100%.
- **Supplier on-time delivery (OTD):** jumlah PO line yang diterima pada atau sebelum promised receipt date ÷ total PO line yang telah jatuh tempo dan memiliki status receipt final/tercatat × 100%. Definisi cohort harus konsisten.
- **Stock cover (days):** latest available stock ÷ average daily forecast demand dalam horizon yang ditentukan. Jika demand nol, tampilkan N/A.
- **7-day stockout risk:** projected stock setelah confirmed inbound dalam 7 hari dikurangi forecast demand 7 hari. Risiko bila hasilnya di bawah safety stock; kritis bila di bawah nol.
- **Inventory value:** latest on-hand quantity × unit cost, berdasarkan snapshot terbaru yang berlaku.
- **Shipment delay rate:** jumlah shipment due yang delivery date aktual lebih lambat dari promised date ÷ seluruh shipment due yang telah memiliki delivery outcome atau overdue.

Semua KPI harus memiliki unit, timestamp data terakhir, definisi denominator, dan penanganan missing values.

## 10. Demo business scenario

Nama demo: **Nusantara Distribusi Pangan (NDP)** — entitas fiktif. Perusahaan mendistribusikan produk FMCG ke modern trade, minimarket, grosir, dan toko tradisional melalui beberapa warehouse di Indonesia.

- Hub/warehouse demo: Jakarta, Bandung, Semarang, Surabaya, Bandar Lampung, Medan, Makassar.
- Kategori: beverages, instant food, cooking ingredients, dairy, personal care, household.
- Moda distribusi: truck, van, third-party logistics.
- Satuan: unit/carton; semua kuantitas dinyatakan eksplisit dalam dataset.
- Mata uang: IDR.
- Zona waktu operasional: Asia/Jakarta (WIB) sebagai default demo.
- Tantangan yang disimulasikan: demand spike, low stock cover, supplier late receipt, short delivery, delayed shipment, event scan gap, dan perbedaan performa antar-region.

Nama perusahaan, SKU, brands, supplier, customer, transaksi, dan SOP adalah fiktif. Kota dan provinsi adalah lokasi nyata untuk konteks geografi saja.

## 11. Product risks & mitigations

| Risiko | Dampak | Mitigasi |
|---|---|---|
| LLM mengarang penyebab | Keputusan salah | Bedakan facts/hypotheses; wajib cite evidence; abstain jika data tidak cukup |
| Text-to-SQL menghasilkan query berbahaya | Kebocoran/kerusakan data | Read-only DB role, parser/validator, allowlist, timeout, limit, audit |
| Data sintetis tidak konsisten | KPI tidak masuk akal | Referential integrity checks dan deterministic generator |
| KPI ditafsirkan berbeda | Laporan tidak konsisten | KPI glossary dan unit tests |
| Local LLM lambat | UX buruk | Async job/streaming, timeout, graceful fallback, model config |
| Banyak agents menulis file sama | Merge conflict | File ownership, interface freeze, branch/worktree, orchestrator integration |
| Scope membesar | MVP tidak selesai | Prioritas Must/Should/Could; approval untuk scope change |

## 12. Open decisions for discovery

Semua item berikut berstatus **PROPOSED**, bukan final sampai disetujui user:

1. Stack baseline: Next.js + TypeScript, FastAPI + Python, PostgreSQL + pgvector, LangGraph, Ollama/local LLM, Docker Compose.
2. Demo volume: 7 warehouse, 20 SKU, 10 supplier, 30–45 hari history, 14 hari forecast, ratusan order/shipment.
3. Bahasa UI: Bahasa Indonesia; istilah teknis/KPI boleh bilingual.
4. Auth: local seeded users + role-based access untuk MVP.
5. Reports: Markdown dan CSV lebih dulu; PDF menyusul bila diperlukan.
6. Dokumen RAG MVP: seeded Markdown SOP; file upload pada fase berikutnya.
7. Deployment: local Docker first; deployment server/cloud ditentukan setelah resource target jelas.
