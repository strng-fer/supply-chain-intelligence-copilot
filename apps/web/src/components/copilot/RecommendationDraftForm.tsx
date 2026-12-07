"use client";

import Link from "next/link";
import { useState } from "react";
import { btnOutline, btnPrimary, inputCls } from "@/components/ui/controls";
import { apiFetch, ApiError, type Schemas } from "@/lib/api";

type Rec = Schemas["app__schemas__copilot__Recommendation"];
const TYPES = [
  ["REORDER_SUGGESTION", "Saran reorder"],
  ["SUPPLIER_ESCALATION", "Eskalasi supplier"],
  ["DELIVERY_INVESTIGATION", "Investigasi pengiriman"],
] as const;
const TARGET_KEYS = ["warehouse_id", "sku_id", "supplier_id", "shipment_id"] as const;

export function RecommendationDraftForm({
  rec,
  answer,
  onClose,
}: {
  rec: Rec;
  answer: Schemas["CopilotAnswer"];
  onClose: () => void;
}) {
  const [type, setType] = useState<string>(rec.type ?? "DELIVERY_INVESTIGATION");
  const [title, setTitle] = useState(rec.text.slice(0, 200));
  const [rationale, setRationale] = useState(`${rec.text}\n\nSumber: jawaban Copilot untuk "${answer.question}".`);
  const [error, setError] = useState<string | null>(null);
  const [created, setCreated] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const rawTarget = (rec.target ?? {}) as Record<string, unknown>;
  const target = Object.fromEntries(
    TARGET_KEYS.filter((k) => typeof rawTarget[k] === "string").map((k) => [k, rawTarget[k] as string]),
  );
  const refs = [
    ...(answer.evidence?.analytics ?? []).map((e) => ({ kind: "analytics", id: e.evidence_id, query_id: e.query_id })),
    ...(answer.evidence?.documents ?? []).map((d) => ({
      kind: "document",
      id: d.citation_id,
      document_id: d.document_id,
      chunk_id: d.chunk_id,
    })),
  ].slice(0, 50);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const r = await apiFetch<Schemas["RecommendationDetail"]>("/recommendations", {
        method: "POST",
        body: { type, title, rationale, target, evidence_refs: refs, source_message_id: answer.message_id },
      });
      setCreated(r.id);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Gagal membuat draft.");
    } finally {
      setBusy(false);
    }
  }

  if (created) {
    return (
      <div
        role="status"
        className="rounded-none border border-[#9ed6c4] border-l-[3px] border-l-success-btn bg-[#ebf7f3] p-3 text-sm text-ink"
      >
        Draft rekomendasi tersimpan (status DRAFT). Tidak ada tindakan ke sistem eksternal.{" "}
        <Link className="font-medium text-link underline" href={`/approvals?id=${created}`}>
          Buka di Approvals
        </Link>
      </div>
    );
  }

  return (
    <form
      onSubmit={submit}
      className="space-y-3 rounded-none border border-navy-teal/40 bg-canvas p-4 text-sm shadow-[var(--shadow-level-1)]"
      aria-label="Buat draft rekomendasi"
    >
      <p className="font-mono text-xs text-ink-muted">
        Ini hanya membuat draft di workflow demo. Tidak ada PO, perubahan stok, atau pesan yang dikirim.
      </p>
      <label className="flex flex-col gap-1 font-mono text-[11px] uppercase tracking-[0.04em] text-navy-teal">
        Tipe
        <select className={inputCls} value={type} onChange={(e) => setType(e.target.value)}>
          {TYPES.map(([v, l]) => (
            <option key={v} value={v}>
              {l}
            </option>
          ))}
        </select>
      </label>
      <label className="flex flex-col gap-1 font-mono text-[11px] uppercase tracking-[0.04em] text-navy-teal">
        Judul
        <input
          required
          maxLength={200}
          className={inputCls}
          value={title}
          onChange={(e) => setTitle(e.target.value)}
        />
      </label>
      <label className="flex flex-col gap-1 font-mono text-[11px] uppercase tracking-[0.04em] text-navy-teal">
        Alasan
        <textarea
          maxLength={4000}
          rows={4}
          className="rounded-none border border-input-border bg-canvas p-2.5 text-sm text-ink focus:border-link"
          value={rationale}
          onChange={(e) => setRationale(e.target.value)}
        />
      </label>
      <p className="font-mono text-xs text-ink-muted">
        Target:{" "}
        {Object.keys(target).length
          ? Object.entries(target)
              .map(([k, v]) => `${k}=${v}`)
              .join(", ")
          : "tidak ada"}{" "}
        · {refs.length} referensi bukti
      </p>
      {error && (
        <p role="alert" className="text-sm font-medium text-critical">
          {error}
        </p>
      )}
      <div className="flex flex-wrap gap-2">
        <button type="submit" disabled={busy} className={btnPrimary}>
          {busy ? "Menyimpan…" : "Simpan draft"}
        </button>
        <button type="button" onClick={onClose} className={btnOutline}>
          Batal
        </button>
      </div>
    </form>
  );
}
