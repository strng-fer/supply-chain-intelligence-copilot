"use client";

import { Info } from "lucide-react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import { StateBadge } from "@/components/ui/badges";
import { Card, EmptyState, ErrorState, LoadingSkeleton, PageHeader } from "@/components/ui/basics";
import { SelectField } from "@/components/ui/controls";
import { DataTable } from "@/components/ui/DataTable";
import { apiFetch, ApiError, type Schemas } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { useApi } from "@/lib/useApi";

type Rec = Schemas["app__schemas__recommendations__Recommendation"];
type Detail = Schemas["RecommendationDetail"];

const TYPE_LABEL: Record<string, string> = {
  REORDER_SUGGESTION: "Saran reorder",
  SUPPLIER_ESCALATION: "Eskalasi supplier",
  DELIVERY_INVESTIGATION: "Investigasi pengiriman",
};
const ACTION_LABEL: Record<string, string> = {
  SUBMIT: "Kirim untuk review",
  APPROVE: "Setujui",
  REJECT: "Tolak",
  REQUEST_REVISION: "Minta revisi",
  CANCEL: "Batalkan",
};
const NEEDS_COMMENT = new Set(["REJECT", "REQUEST_REVISION"]);
const STATUSES = ["DRAFT", "PENDING_REVIEW", "APPROVED", "REJECTED", "CANCELLED"];

function RecommendationDetailCard({ id, onChanged }: { id: string; onChanged: () => void }) {
  const { data, error, loading, reload } = useApi<Detail>(`/recommendations/${id}`);
  const [comment, setComment] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const [actionError, setActionError] = useState<ApiError | null>(null);
  const [done, setDone] = useState<string | null>(null);

  async function act(action: string) {
    if (!data) return;
    if (NEEDS_COMMENT.has(action) && !comment.trim()) {
      setActionError(new ApiError(422, "VALIDATION_ERROR", "Komentar wajib diisi untuk menolak atau meminta revisi."));
      return;
    }
    setBusy(action);
    setActionError(null);
    const body = { comment: comment.trim() || null, version: data.version };
    try {
      if (action === "SUBMIT") await apiFetch(`/recommendations/${id}/submit`, { method: "POST", body });
      else if (action === "CANCEL") await apiFetch(`/recommendations/${id}/cancel`, { method: "POST", body });
      else await apiFetch(`/recommendations/${id}/decision`, { method: "POST", body: { ...body, decision: action } });
      setComment("");
      setDone(action);
      reload();
      onChanged();
    } catch (e) {
      setActionError(e instanceof ApiError ? e : new ApiError(0, "ERROR", String(e)));
    } finally {
      setBusy(null);
    }
  }

  if (error) return <ErrorState error={error} onRetry={reload} />;
  if (loading || !data) return <Card><LoadingSkeleton rows={6} /></Card>;
  const target = Object.entries((data.target ?? {}) as Record<string, unknown>).filter(([, v]) => v);

  return (
    <Card title={data.title} actions={<StateBadge status={data.status} />}>
      <p role="note" className="mb-3 flex gap-2 rounded-md border border-accent/30 bg-accent/5 p-2 text-xs">
        <Info aria-hidden className="h-4 w-4 text-accent" /> {data.notice ?? "Workflow approval ini disimulasikan. Tidak ada tindakan ke sistem eksternal."}
      </p>
      <dl className="grid grid-cols-2 gap-3 text-sm">
        <div><dt className="text-xs text-muted">Tipe</dt><dd>{TYPE_LABEL[data.type] ?? data.type}</dd></div>
        <div><dt className="text-xs text-muted">Dibuat oleh</dt><dd>{String((data.created_by as Record<string, unknown>)?.display_name ?? "")} · {formatDateTime(data.created_at)}</dd></div>
        <div className="col-span-2"><dt className="text-xs text-muted">Target</dt><dd>{target.length ? target.map(([k, v]) => `${k}: ${String(v)}`).join(" · ") : "—"}</dd></div>
        <div className="col-span-2"><dt className="text-xs text-muted">Alasan</dt><dd className="whitespace-pre-wrap">{data.rationale || "—"}</dd></div>
        <div className="col-span-2"><dt className="text-xs text-muted">Referensi bukti</dt><dd className="text-xs">{(data.evidence_refs ?? []).length} referensi{data.source_message_id ? " · dari jawaban Copilot" : ""}</dd></div>
      </dl>
      {data.available_actions.length > 0 && (
        <div className="mt-4 space-y-2 border-t border-line pt-3">
          <label className="flex flex-col gap-1 text-sm">
            Komentar (wajib untuk tolak / minta revisi)
            <textarea rows={2} maxLength={2000} value={comment} onChange={(e) => setComment(e.target.value)} className="rounded-md border border-line p-2" />
          </label>
          <div className="flex flex-wrap gap-2">
            {data.available_actions.map((a) => (
              <button key={a} type="button" disabled={!!busy} onClick={() => void act(a)} className={`rounded-md px-3 py-1.5 text-sm disabled:opacity-50 ${a === "APPROVE" ? "bg-success text-white" : a === "REJECT" ? "bg-critical text-white" : "border border-line"}`}>
                {busy === a ? "Memproses…" : ACTION_LABEL[a] ?? a}
              </button>
            ))}
          </div>
        </div>
      )}
      {done === "APPROVE" && <p role="status" className="mt-2 text-sm text-success">Disetujui dalam workflow demo — tidak ada tindakan ke sistem eksternal.</p>}
      {actionError && <div className="mt-2"><ErrorState error={actionError} /></div>}
      <h3 className="mt-4 text-xs font-semibold uppercase tracking-wide text-muted">Riwayat (audit)</h3>
      <ol className="mt-1 space-y-1 text-xs">
        {data.events.map((e) => (
          <li key={e.id}>
            {formatDateTime(e.created_at)} · <b>{e.actor_username}</b> ({e.actor_role}) · {e.action}: {e.from_status ?? "—"} → {e.to_status}
            {e.comment && <span className="block pl-3 text-muted">“{e.comment}”</span>}
          </li>
        ))}
      </ol>
    </Card>
  );
}

export default function ApprovalsPage() {
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const [status, setStatus] = useState<string | null>(null);
  const [page, setPage] = useState(1);
  const list = useApi<Schemas["RecommendationPage"]>("/recommendations", { status, page, page_size: 25 });
  const selected = params.get("id");
  const select = (id: string) => {
    const next = new URLSearchParams(params.toString());
    next.set("id", id);
    router.replace(`${pathname}?${next.toString()}`, { scroll: false });
  };

  return (
    <>
      <PageHeader title="Approvals" description="Draft rekomendasi dan review manager. Semua status hanya ada di aplikasi demo; tidak ada PO, perubahan stok, booking transport, atau pesan eksternal." />
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-5">
        <Card className="xl:col-span-3" title="Rekomendasi">
          <div className="mb-3"><SelectField label="Status" value={status ?? undefined} onChange={(v) => { setStatus(v); setPage(1); }} options={STATUSES.map((s) => ({ value: s, label: s.replace("_", " ") }))} /></div>
          <DataTable<Rec>
            caption="Daftar rekomendasi"
            loading={list.loading}
            error={list.error}
            onRetry={list.reload}
            rows={list.data?.items}
            rowKey={(r) => r.id}
            total={list.data?.total}
            page={page}
            pageSize={list.data?.page_size}
            onPageChange={setPage}
            emptyMessage="Belum ada rekomendasi. Buat draft dari jawaban Copilot."
            columns={[
              { key: "title", header: "Judul", render: (r) => <button type="button" className="max-w-[280px] truncate text-left text-accent hover:underline" onClick={() => select(r.id)}>{r.title}</button> },
              { key: "type", header: "Tipe", render: (r) => TYPE_LABEL[r.type] ?? r.type },
              { key: "created_by", header: "Dibuat oleh", render: (r) => String((r.created_by as Record<string, unknown>)?.username ?? "") },
              { key: "updated_at", header: "Diperbarui", render: (r) => formatDateTime(r.updated_at) },
              { key: "status", header: "Status", render: (r) => <StateBadge status={r.status} /> },
            ]}
          />
        </Card>
        <div className="xl:col-span-2">
          {selected ? <RecommendationDetailCard key={selected} id={selected} onChanged={list.reload} /> : <Card><EmptyState title="Pilih rekomendasi untuk melihat detail." /></Card>}
        </div>
      </div>
    </>
  );
}
