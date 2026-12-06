# Agent Execution Protocol

## 1. Non-negotiable rule: clarify first, code later

Agent wajib menyelesaikan specification discovery dan memperoleh persetujuan eksplisit user sebelum melakukan implementasi. Aturan ini berlaku untuk orchestrator, subagents, dan agent yang dijalankan di tool/IDE lain.

### Allowed before approval

- Membaca spesifikasi dan source files.
- Melihat struktur folder, git status, versi runtime, dan konfigurasi tanpa mengubahnya.
- Menyusun pertanyaan, Specification Register, risk list, dan usulan stack.
- Membuat diagram atau implementation plan sebagai dokumen sementara.

### Forbidden before approval

- Menulis/mengedit/menghapus source code atau file konfigurasi project.
- Membuat database, menjalankan migration/seed, atau mengubah schema.
- Menginstal/menghapus/update package atau mengubah lockfile.
- Mengunduh model/weights atau menjalankan proses berat.
- Menjalankan deployment, publish, push, atau menghubungkan layanan eksternal.
- Menimpa file existing atau mengubah branch kerja.

## 2. Discovery session structure

Gunakan satu sesi pertanyaan terkelompok. Agent boleh memberi rekomendasi default tetapi harus menandainya sebagai `PROPOSED` dan meminta user mengonfirmasi. Jangan mengajukan pertanyaan yang sudah dijawab eksplisit.

### Group A — Product & business

1. Siapa primary user: Supply Chain Manager, Logistics Manager, Inventory Planner, Procurement, atau Analyst?
2. Tiga masalah yang wajib dijawab MVP apa saja?
3. Apakah MVP harus fokus ke dashboard + copilot, atau harus mencakup report dan approval sejak awal?
4. UI utama menggunakan Bahasa Indonesia, English, atau bilingual?

### Group B — Platform & experience

5. Apakah aplikasi web desktop-first sudah sesuai?
6. Apakah perlu login dan role sejak MVP? Role apa saja?
7. Apakah layout design yang diusulkan (sidebar, topbar filter, KPI, chart, table, AI panel) disetujui?
8. Apakah export Markdown/CSV cukup untuk MVP atau perlu PDF/Excel?

### Group C — Stack & environment

9. Apakah boleh menggunakan Next.js + TypeScript, FastAPI + Python, PostgreSQL + pgvector, LangGraph, Ollama, Docker Compose?
10. Apakah repo baru atau repo existing? Jika existing, branch dan area yang tidak boleh disentuh?
11. OS, CPU, RAM, GPU/VRAM, dan apakah Docker tersedia?
12. Apakah LLM harus full local/offline? Model apa yang sudah ada atau boleh diunduh?
13. Apakah Redis/job queue diperlukan, atau MVP cukup synchronous + streaming?

### Group D — AI behavior

14. Tipe pertanyaan apa saja yang wajib didukung: KPI lookup, trend analysis, RCA, SOP Q&A, hypothetical scenario, report generation?
15. Apakah Text-to-SQL harus menampilkan query preview kepada user?
16. Dokumen RAG: seeded Markdown cukup, atau perlu PDF/DOCX upload dari MVP?
17. Bagaimana format jawaban dan citation yang diinginkan?
18. Apakah multi-agent hanya untuk tugas kompleks (hybrid/RCA/report) dan workflow sederhana tetap deterministic?

### Group E — Synthetic data

19. Apakah skenario NDP dengan 7 kota/warehouse dan kategori FMCG yang disiapkan sudah sesuai?
20. Berapa volume yang diinginkan: small (untuk laptop), medium, atau large (untuk load test)?
21. Apakah periode sejarah 30–90 hari dan forecast 14 hari cukup?
22. Apakah perlu memasukkan skenario khusus: promo demand spike, supplier late, partial receipt, shipment delay, warehouse shortage?
23. Apakah semua entity harus fiktif, sementara kota/provinsi Indonesia nyata untuk konteks?

### Group F — KPI & approval

24. Apakah rumus KPI pada `DATA_DICTIONARY.md` disetujui atau punya definisi perusahaan sendiri?
25. Horizon inventory risk default 7 hari atau angka lain?
26. Rekomendasi apa saja yang dapat dibuat oleh AI: reorder suggestion, supplier escalation draft, delivery investigation, redistribution suggestion?
27. Siapa yang boleh submit, approve, reject, dan melihat audit log?
28. Apakah approval hanya simulasi (tanpa external side effect) disetujui?

### Group G — Deployment & quality

29. Target deployment: local laptop, internal server, VPS/cloud, atau belum diputuskan?
30. Apakah production-like deployment memerlukan reverse proxy/TLS, backup, monitoring, dan audit retention sejak awal?
31. Target performa, jumlah concurrent users, dan batas resource?
32. Kriteria keberhasilan demo/portfolio apa yang paling penting?
33. Apakah test otomatis (unit + integration + E2E) wajib sebelum selesai?

### Group H — Delivery preferences

34. Apakah agent boleh membuat/merombak struktur folder? Apakah ada naming convention?
35. Apakah subagents dan git worktree/branch terpisah tersedia di coding environment?
36. Apakah agent boleh menambah dependencies open-source jika alasannya dicatat?
37. Bentuk hasil akhir yang diharapkan: source code, dokumentasi, demo dataset, screenshot, video walkthrough, atau semuanya?

## 3. How to ask efficiently

- Tampilkan pertanyaan yang masih `OPEN` atau keputusan `PROPOSED` penting saja.
- Untuk tiap item, beri rekomendasi singkat dan pilihan `terima default / ubah`.
- Izinkan jawaban ringkas seperti `A1=Manager; A2=stockout, delay, supplier; C1=setujui default`.
- User dapat menulis `setujui semua default` bila seluruh usulan diterima.
- Jangan meminta user mengonfirmasi detail implementasi internal yang tidak memengaruhi produk.
- Bila jawaban saling bertentangan, tanyakan hanya konflik tersebut sebelum mengunci baseline.

## 4. Specification Register template

```markdown
# Specification Register

| ID | Domain | Decision | Status | User answer / approved value | Impact |
|---|---|---|---|---|---|
| SPEC-001 | Stack | Frontend framework | PROPOSED | Next.js + TypeScript | High |
| SPEC-002 | AI | Local LLM runtime | OPEN | TBD | High |
| SPEC-003 | Data | Dataset scale | PROPOSED | Medium | Medium |

Specification locked: false
Approved by user: pending
Approval message/date: pending
```

A `PROPOSED` value is not an approved value. Only explicit user confirmation changes status to `CONFIRMED`.

## 5. Specification lock

Before implementation, orchestrator must present:

- Product scope and MVP exclusions.
- Target users and user journeys.
- Stack/runtime/model/provider choices.
- Data volume, entity geography, synthetic scenarios, and KPI definitions.
- Screen list and UX priorities.
- AI workflow/tool permissions and RAG source policy.
- Auth/RBAC, deployment, security, and quality targets.
- Known constraints, risks, assumptions, and open items (open items affecting implementation must be zero).

Then ask exactly one approval question:

> Apakah Specification Baseline ini sudah benar dan boleh saya jadikan acuan implementasi?

Do not infer approval from silence, a request to “lanjut diskusi”, or acceptance of only one subset. If the user says yes/setuju, mark the baseline locked. If they change a decision, update and request approval again.

## 6. Post-approval planning gate

After `SPECIFICATION_LOCKED = true`:

1. Inspect repository state and establish a safe branch/worktree strategy.
2. Freeze shared contracts: DB schema, API payloads, error model, design tokens, event types, agent state.
3. Create task breakdown in `IMPLEMENTATION_PLAN.md`.
4. Assign file ownership and dependencies to subagents.
5. Define integration checkpoints and acceptance tests.
6. Start parallel work only for independent modules.

## 7. Change control

A change is material if it affects scope, data model, core KPI formulas, authentication/permissions, model/provider, architecture, deployment, external side effects, or acceptance criteria. Material changes require user approval and a revised baseline. Minor refactors, copy fixes, or bug fixes within accepted scope can proceed with a Decision Log entry.

## 8. Recovery and stop conditions

Stop and ask the user when:
- Required credentials or access are unavailable.
- The current repository conflicts with the baseline.
- Existing user files may be overwritten/deleted.
- A requested external side effect is outside the approved scope.
- Data definitions are contradictory or evidence is insufficient.
- A subagent proposes an incompatible schema/API change.

Never fake test results, data provenance, deployment status, performance numbers, or approvals.
