"use client";

import { Info } from "lucide-react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import { StateBadge } from "@/components/ui/badges";
import { Card, EmptyState, ErrorState, LoadingSkeleton, PageHeader } from "@/components/ui/basics";
import { btnCritical, btnOutline, btnPrimary, btnSuccess, SelectField } from "@/components/ui/controls";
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

function actionBtnCls(action: string) {
  if (action === "SUBMIT") return btnPrimary;
  if (action === "APPROVE") return btnSuccess;
  if (action === "REJECT") return btnCritical;
  return btnOutline;
}

function RecommendationDetailCard({ id, onChanged }: { id: string; onChanged: () => void }) {
  const { data, error, loading, reload } = useApi<Detail>(`/recommendations/${id}`);
  const [comment, setComment] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const [actionError, setActionError] = useState<ApiError | null>(null);
  const [done, setDone] = useState<string | null>(null);

  async function act(action: string) {
    if (!data) return;
    if (NEEDS_COMMENT.has(action) && !comment.trim()) {
      setActionError(
        new ApiError(422, "VALIDATION_ERROR", "Komentar wajib diisi untuk menolak atau meminta revisi."),
      );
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
  if (loading || !data) {
    return (
      <Card>
        <LoadingSkeleton rows={6} label="Memuat detail rekomendasi..." />
      </Card>
    );
  }
  const target = Object.entries((data.target ?? {}) as Record<string, unknown>).filter(([, v]) => v);

  return (
    <Card
      variant="elevated"
      eyebrow="Detail Rekomendasi"
      title={data.title}
      actions={<StateBadge status={data.status} />}
    >
      <p
        role="note"
        className="mb-4 flex gap-2 border border-[#bdd4ea] border-l-[3px] border-l-link bg-surface-ice p-3 text-xs text-ink"
      >
        <Info aria-hidden className="h-4 w-4 shrink-0 text-link" />{" "}
        {data.notice ?? "Workflow approval ini disimulasikan. Tidak ada tindakan ke sistem eksternal."}
      </p>
      <dl className="grid grid-cols-1 gap-3 text-sm sm:grid-cols-2">
        <div className="border border-hairline bg-surface-warm/70 p-3">
          <dt className="font-mono text-[11px] uppercase tracking-[0.04em] text-ink-muted">Tipe</dt>
          <dd className="mt-1 font-medium text-ink">{TYPE_LABEL[data.type] ?? data.type}</dd>
        </div>
        <div className="border border-hairline bg-surface-warm/70 p-3">
          <dt className="font-mono text-[11px] uppercase tracking-[0.04em] text-ink-muted">Dibuat oleh</dt>
          <dd className="mt-1 text-ink">
            {String((data.created_by as Record<string, unknown>)?.display_name ?? "")} ·{" "}
            <span className="font-mono text-xs text-ink-muted">{formatDateTime(data.created_at)}</span>
          </dd>
        </div>
        <div className="border border-hairline bg-surface-warm/70 p-3 sm:col-span-2">
          <dt className="font-mono text-[11px] uppercase tracking-[0.04em] text-ink-muted">Target</dt>
          <dd className="mt-1 font-mono text-xs text-ink">
            {target.length ? target.map(([k, v]) => `${k}: ${String(v)}`).join(" · ") : "-"}
          </dd>
        </div>
        <div className="border border-hairline bg-surface-warm/70 p-3 sm:col-span-2">
          <dt className="font-mono text-[11px] uppercase tracking-[0.04em] text-ink-muted">Alasan</dt>
          <dd className="mt-1 whitespace-pre-wrap leading-relaxed text-ink">{data.rationale || "-"}</dd>
        </div>
        <div className="border border-hairline bg-surface-warm/70 p-3 sm:col-span-2">
          <dt className="font-mono text-[11px] uppercase tracking-[0.04em] text-ink-muted">Referensi bukti</dt>
          <dd className="mt-1 font-mono text-xs text-ink">
            {(data.evidence_refs ?? []).length} referensi
            {data.source_message_id ? " · dari jawaban Copilot" : ""}
          </dd>
        </div>
      </dl>
      {data.available_actions.length > 0 && (
        <div className="mt-4 space-y-3 border-t border-hairline pt-4">
          <label className="flex flex-col gap-1.5 font-mono text-[11px] uppercase tracking-[0.04em] text-navy-teal">
            Komentar (wajib untuk tolak / minta revisi)
            <textarea
              rows={2}
              maxLength={2000}
              value={comment}
              onChange={(e) => setComment(e.target.value)}
              className="rounded-none border border-input-border bg-canvas p-2.5 font-sans text-sm normal-case tracking-normal text-ink focus:border-link"
            />
          </label>
          <div className="flex flex-wrap gap-2">
            {data.available_actions.map((a) => (
              <button
                key={a}
                type="button"
                disabled={!!busy}
                onClick={() => void act(a)}
                className={actionBtnCls(a)}
              >
                {busy === a ? "Memproses…" : ACTION_LABEL[a] ?? a}
              </button>
            ))}
          </div>
        </div>
      )}
      {done === "APPROVE" && (
        <p role="status" className="mt-3 border border-[#9ed6c4] bg-[#ebf7f3] p-2.5 text-sm font-medium text-[#006644]">
          Disetujui dalam workflow demo, tidak ada tindakan ke sistem eksternal.
        </p>
      )}
      {actionError && (
        <div className="mt-3">
          <ErrorState error={actionError} />
        </div>
      )}
      <h3 className="mt-5 border-b border-hairline pb-1 font-mono text-[11px] font-medium uppercase tracking-[0.06em] text-navy-teal">
        Riwayat (audit)
      </h3>
      <ol className="mt-2 space-y-2 text-xs">
        {data.events.map((e) => (
          <li key={e.id} className="border-l-2 border-hairline pl-3">
            <span className="font-mono text-ink-muted">{formatDateTime(e.created_at)}</span> ·{" "}
            <strong className="font-medium text-ink">{e.actor_username}</strong> ({e.actor_role}) ·{" "}
            <span className="font-mono text-ink">
              {e.action}: {e.from_status ?? "-"} → {e.to_status}
            </span>
            {e.comment && <span className="mt-0.5 block text-ink-muted">“{e.comment}”</span>}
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
      <PageHeader
        eyebrow="Workflow Governance"
        title="Approvals"
        description="Draft rekomendasi dan review manager. Semua status hanya ada di aplikasi demo; tidak ada PO, perubahan stok, booking transport, atau pesan eksternal."
      />
      <div className="grid grid-cols-1 gap-5 xl:grid-cols-5">
        <Card className="xl:col-span-3" eyebrow="Daftar Antrean" title="Rekomendasi">
          <div className="mb-4">
            <SelectField
              label="Status"
              value={status ?? undefined}
              onChange={(v) => {
                setStatus(v);
                setPage(1);
              }}
              options={STATUSES.map((s) => ({ value: s, label: s.replace("_", " ") }))}
            />
          </div>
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
              {
                key: "title",
                header: "Judul",
                render: (r) => (
                  <button
                    type="button"
                    className="max-w-[280px] truncate text-left font-medium text-link hover:underline"
                    onClick={() => select(r.id)}
                  >
                    {r.title}
                  </button>
                ),
              },
              { key: "type", header: "Tipe", render: (r) => TYPE_LABEL[r.type] ?? r.type },
              {
                key: "created_by",
                header: "Dibuat oleh",
                render: (r) => String((r.created_by as Record<string, unknown>)?.username ?? ""),
              },
              {
                key: "updated_at",
                header: "Diperbarui",
                render: (r) => <span className="font-mono text-xs">{formatDateTime(r.updated_at)}</span>,
              },
              { key: "status", header: "Status", render: (r) => <StateBadge status={r.status} /> },
            ]}
          />
        </Card>
        <div className="xl:col-span-2">
          {selected ? (
            <RecommendationDetailCard key={selected} id={selected} onChanged={list.reload} />
          ) : (
            <Card>
              <EmptyState title="Pilih rekomendasi untuk melihat detail." />
            </Card>
          )}
        </div>
      </div>
    </>
  );
}
