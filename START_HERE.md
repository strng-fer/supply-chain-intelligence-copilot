# START HERE — Mandatory Agent Entry Point

## Tujuan
Bangun **Supply Chain Intelligence Copilot**, aplikasi web dashboard dan AI assistant untuk operasi supply chain FMCG/logistik Indonesia. Gunakan dataset demo sintetis yang disediakan. Detail produk dan arsitektur awal ada di folder `docs/`.

## Instruksi paling penting

**JANGAN mulai implementasi pada turn pertama.** Jangan membuat/mengedit source code, menjalankan migration, menginstal dependencies, menghapus file, atau mengubah konfigurasi project sebelum proses specification discovery selesai dan user menyetujui Specification Baseline.

Agent boleh membaca repository dan dokumen spesifikasi untuk memahami konteks. Agent boleh melakukan inspeksi read-only seperti melihat struktur folder, `git status`, versi runtime, dan file konfigurasi tanpa mengubah apa pun.

## Fase 0 — Discovery gate (wajib)

1. Baca seluruh file berikut: `README.md`, `docs/PRD.md`, `docs/PRODUCT_DESIGN.md`, `docs/TECHNICAL_BLUEPRINT.md`, `docs/DATA_DICTIONARY.md`, `docs/AGENT_ORCHESTRATION.md`, `docs/EXECUTION_PROTOCOL.md`, `docs/SECURITY_PRIVACY.md`, dan `docs/ACCEPTANCE_TESTS.md`.
2. Inspeksi repository secara read-only. Catat stack yang sudah ada, konvensi, batasan runtime, dan file yang tidak boleh diubah.
3. Buat **Specification Register** yang membedakan:
   - `CONFIRMED`: secara eksplisit sudah diberikan user;
   - `PROPOSED`: rekomendasi dari agent yang menunggu persetujuan;
   - `OPEN`: belum diketahui dan perlu ditanyakan;
   - `NOT_APPLICABLE`: tidak relevan untuk scope saat ini.
4. Ajukan pertanyaan dalam **satu sesi discovery yang terstruktur**, dikelompokkan agar user dapat menjawab sekaligus. Jangan mengulang hal yang sudah terjawab di percakapan atau dokumen.
5. Tanyakan semua keputusan yang dapat mengubah arsitektur, scope, UX, data, security, deployment, atau acceptance criteria. Gunakan pertanyaan dengan opsi rekomendasi/default supaya mudah dijawab. User boleh menerima default dengan menulis `setujui default` untuk item tersebut.
6. Jangan menanyakan hal kosmetik kecil apabila sudah ada keputusan yang cukup di dokumen. Catat sebagai default yang bisa diubah kemudian.
7. Setelah user menjawab, perbarui register. Tampilkan ringkasan spesifikasi final, daftar keputusan, asumsi, out-of-scope, dan risiko.
8. Minta persetujuan eksplisit dengan kalimat yang jelas: **“Apakah Specification Baseline ini sudah benar dan boleh saya jadikan acuan implementasi?”**
9. Hanya jika user menjawab ya/setuju secara eksplisit, tandai `SPECIFICATION_LOCKED = true` dan lanjut ke fase 1. Jika user meminta perubahan, revisi register dan minta persetujuan ulang.

### Pertanyaan discovery minimum

Tanyakan atau konfirmasi area berikut. Jangan menganggap jawaban usulan sebagai persetujuan:

- Produk: target pengguna utama, keputusan bisnis yang paling penting, MVP vs fitur lanjutan, bahasa UI.
- Platform: web desktop-first atau responsive, single tenant atau multi tenant, autentikasi/role.
- Stack: apakah boleh memakai Next.js + FastAPI + PostgreSQL/pgvector + LangGraph + Ollama, atau ada stack wajib.
- LLM: local-only, self-hosted, atau provider eksternal opsional; batas RAM/VRAM; model yang sudah tersedia.
- RAG: format dokumen, kebutuhan upload, dukungan PDF/DOCX, sumber sitasi.
- Text-to-SQL: tabel yang boleh diakses, batas kompleksitas, apakah query preview wajib.
- Data demo: volume data, periode, daftar wilayah/warehouse, kategori produk, skenario anomali yang perlu disimulasikan.
- KPI: definisi OTIF, fill rate, stock cover, stockout risk, supplier OTD, dan metrik utama lainnya.
- Dashboard: halaman dan visualisasi prioritas, filter, drill-down, export.
- Agent workflow: jenis pertanyaan yang didukung, kapan perlu multi-agent, format RCA/report.
- Approval: jenis rekomendasi yang boleh dibuat dan siapa yang boleh menyetujui; tegaskan tidak ada aksi ke sistem eksternal pada MVP.
- Deployment: local Docker, server internal, cloud, kebutuhan GPU, backup/observability.
- Quality: target latency, ukuran dataset, test coverage, acceptance criteria dan batas biaya.
- Repo: apakah repository existing harus dipertahankan, branch strategy, izin menambah/menghapus dependencies.

## Fase 1 — Lock specification & planning

Setelah persetujuan:

1. Simpan `SPECIFICATION_BASELINE.md` berisi jawaban final dan `DECISION_LOG.md` berisi keputusan yang memengaruhi implementasi.
2. Buat implementation plan dengan modul, dependency graph, owner/subagent, input/output, file ownership, test gate, dan risiko integrasi.
3. Identifikasi pekerjaan yang bisa paralel dan yang harus serial. Jangan menjalankan dua subagent yang mengedit file yang sama secara bersamaan.
4. Tetapkan kontrak API, schema database, event model, dan design tokens sebelum implementasi paralel dimulai.
5. Pecah pekerjaan menjadi issue/task kecil dengan Definition of Done yang terukur.
6. Minta approval user atas plan jika ada perubahan material dari Specification Baseline. Untuk perubahan nonmaterial, catat di Decision Log.

## Fase 2 — Modular implementation

- Orchestrator mengelola sequencing dan integrasi; subagent hanya mengerjakan scope yang ditugaskan.
- Gunakan branch/worktree terpisah bila tool mendukung. Jika tidak, serialkan perubahan yang berpotensi konflik.
- Setiap subagent wajib mengembalikan: file yang dibuat/diubah, keputusan, test yang dijalankan, hasil test, keterbatasan, dan handoff.
- Tidak boleh mengarang hasil test. Jika test belum dijalankan, tulis `NOT RUN`.
- Orchestrator meninjau diff, menjalankan test integrasi, dan memastikan tidak ada file user yang tertimpa.

## Fase 3 — Validation & handover

- Jalankan acceptance test dari `docs/ACCEPTANCE_TESTS.md`.
- Verifikasi semua angka dashboard berasal dari query agregasi yang dapat direproduksi.
- Uji prompt injection pada dokumen RAG dan SQL injection / query policy.
- Verifikasi jawaban AI menyebutkan sumber dan rentang data; tampilkan `insufficient evidence` jika data tidak mendukung jawaban.
- Serahkan instruksi setup, `.env.example`, dataset generation, demo scenarios, known limitations, dan langkah deploy.

## Prompt pembuka
Gunakan `prompts/BOOTSTRAP_PROMPT.md` sebagai prompt awal. File itu sengaja mengulang discovery gate agar aturan ini tetap berlaku saat prompt dipakai terpisah.
