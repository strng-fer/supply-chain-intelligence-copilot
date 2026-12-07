"use client";

import { Loader2, RefreshCw } from "lucide-react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import { ModelSettingsPanel } from "@/components/admin/ModelSettingsPanel";
import { StatusBadge } from "@/components/ui/badges";
import { Card, EmptyState, ErrorState, LoadingSkeleton, PageHeader } from "@/components/ui/basics";
import { inputCls } from "@/components/ui/controls";
import { DataTable } from "@/components/ui/DataTable";
import { apiFetch, ApiError, type Schemas } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatDate, formatDateTime, formatNumber } from "@/lib/format";
import { useApi } from "@/lib/useApi";

function AuditLog() {
  const [page, setPage] = useState(1);
  const [eventType, setEventType] = useState("");
  const [username, setUsername] = useState("");
  const q = useApi<Schemas["AuditPage"]>("/audit/events", { page, page_size: 25, event_type: eventType, username });
  return (
    <Card title="Audit log">
      <div className="mb-3 flex flex-wrap gap-2">
        <label className="flex flex-col text-xs text-muted">Event type<input className={inputCls} placeholder="mis. approval.decision" defaultValue={eventType} onBlur={(e) => { setEventType(e.target.value.trim()); setPage(1); }} /></label>
        <label className="flex flex-col text-xs text-muted">Username<input className={inputCls} defaultValue={username} onBlur={(e) => { setUsername(e.target.value.trim()); setPage(1); }} /></label>
      </div>
      <DataTable<Schemas["AuditEvent"]>
        caption="Audit log"
        loading={q.loading}
        error={q.error}
        onRetry={q.reload}
        rows={q.data?.items}
        rowKey={(r) => String(r.id)}
        total={q.data?.total}
        page={page}
        pageSize={q.data?.page_size}
        onPageChange={setPage}
        columns={[
          { key: "occurred_at", header: "Waktu", render: (r) => formatDateTime(r.occurred_at) },
          { key: "username", header: "User", render: (r) => `${r.username ?? "—"} (${r.role ?? "—"})` },
          { key: "event_type", header: "Event" },
          { key: "resource", header: "Resource", render: (r) => r.resource ?? "—" },
          { key: "action", header: "Aksi", render: (r) => r.action ?? "—" },
          { key: "status", header: "Status", render: (r) => <StatusBadge tone={r.status === "success" ? "ok" : r.status === "denied" || r.status === "rejected" ? "critical" : "neutral"}>{r.status}</StatusBadge> },
          { key: "details", header: "Detail", render: (r) => <span className="block max-w-[360px] truncate text-xs text-muted" title={JSON.stringify(r.details)}>{JSON.stringify(r.details)}</span> },
        ]}
      />
    </Card>
  );
}

function Knowledge() {
  const q = useApi<Schemas["KnowledgeSourcesResponse"]>("/knowledge/sources");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<Schemas["ReindexResponse"] | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  async function reindex() {
    setBusy(true);
    setError(null);
    try {
      setResult(await apiFetch<Schemas["ReindexResponse"]>("/knowledge/reindex", { method: "POST" }));
      q.reload();
    } catch (e) {
      setError(e instanceof ApiError ? e : new ApiError(0, "ERROR", String(e)));
    } finally {
      setBusy(false);
    }
  }
  return (
    <Card title="Sumber pengetahuan (SOP)" actions={<button type="button" onClick={() => void reindex()} disabled={busy} className="inline-flex items-center gap-1 rounded-md border border-line px-2 py-1 text-xs disabled:opacity-50">{busy ? <Loader2 aria-hidden className="h-3.5 w-3.5 animate-spin" /> : <RefreshCw aria-hidden className="h-3.5 w-3.5" />} Re-index</button>}>
      {error && <ErrorState error={error} />}
      {result && <p role="status" className="mb-2 text-xs text-muted">Re-index: {formatNumber(result.indexed?.length ?? 0)} diindeks, {formatNumber(result.skipped?.length ?? 0)} dilewati, embeddings {result.embeddings_enabled ? "aktif" : "tidak aktif (pencarian leksikal)"}.</p>}
      <DataTable<Schemas["KnowledgeSource"]>
        caption="Sumber SOP"
        loading={q.loading}
        error={q.error}
        rows={q.data?.items}
        rowKey={(r) => String(r.document_id)}
        columns={[
          { key: "title", header: "Judul" },
          { key: "source_path", header: "File" },
          { key: "version", header: "Versi" },
          { key: "chunk_count", header: "Chunk", align: "right", render: (r) => formatNumber(r.chunk_count) },
          { key: "embedded_chunks", header: "Ber-embedding", align: "right", render: (r) => formatNumber(r.embedded_chunks) },
          { key: "indexed_at", header: "Diindeks", render: (r) => formatDateTime(r.indexed_at) },
        ]}
      />
    </Card>
  );
}

function SystemAndUsers() {
  const sys = useApi<Schemas["AdminSystemResponse"]>("/admin/system");
  const users = useApi<Schemas["AdminUsersResponse"]>("/admin/users");
  const d = sys.data?.database;
  const llm = sys.data?.llm;
  return (
    <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
      <Card title="Kesehatan sistem">
        {sys.error && <ErrorState error={sys.error} onRetry={sys.reload} />}
        {sys.loading && <LoadingSkeleton rows={5} />}
        {d && llm && (
          <dl className="grid grid-cols-2 gap-3 text-sm">
            <div><dt className="text-xs text-muted">Database</dt><dd><StatusBadge tone={d.status === "ok" ? "ok" : "critical"}>{d.status}</StatusBadge></dd></div>
            <div><dt className="text-xs text-muted">Dataset</dt><dd>{d.dataset_name} · per {formatDate(d.as_of_date)}</dd></div>
            <div><dt className="text-xs text-muted">LLM</dt><dd>{llm.configured ? `${llm.provider} · ${llm.model} @ ${llm.base_url_host}` : "Belum dikonfigurasi"}</dd></div>
            <div><dt className="text-xs text-muted">Embedding</dt><dd>{llm.embedding_configured ? `${llm.embedding_provider} · ${llm.embedding_model}` : "Belum dikonfigurasi"}</dd></div>
            <div className="col-span-2"><dt className="text-xs text-muted">Jumlah baris</dt><dd className="text-xs">{Object.entries((d.row_counts ?? {}) as Record<string, number>).map(([k, v]) => `${k}: ${formatNumber(v)}`).join(" · ")}</dd></div>
          </dl>
        )}
        <p className="mt-3 text-xs text-muted">Secret dan password tidak pernah ditampilkan.</p>
      </Card>
      <Card title="Users & roles (akun demo)">
        <DataTable<Schemas["AdminUser"]>
          caption="Daftar user"
          loading={users.loading}
          error={users.error}
          rows={users.data?.items}
          rowKey={(r) => String(r.id)}
          columns={[
            { key: "username", header: "Username" },
            { key: "display_name", header: "Nama" },
            { key: "role", header: "Role" },
            { key: "is_active", header: "Aktif", render: (r) => (r.is_active ? "Ya" : "Tidak") },
            { key: "is_demo_account", header: "Demo", render: (r) => (r.is_demo_account ? "Ya" : "Tidak") },
          ]}
        />
      </Card>
    </div>
  );
}

export default function AdminPage() {
  const { hasRole } = useAuth();
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const isAdmin = hasRole("ADMIN");
  const tabs: [string, string][] = isAdmin
    ? [["system", "Sistem & user"], ["model", "Pengaturan Model AI"], ["knowledge", "Knowledge sources"], ["audit", "Audit log"]]
    : [["audit", "Audit log"], ["model", "Pengaturan Model AI"]];
  const reqTab = params.get("tab");
  const tab = reqTab && tabs.some(([k]) => k === reqTab) ? reqTab : tabs[0][0];

  function selectTab(nextTab: string) {
    const next = new URLSearchParams(params.toString());
    next.set("tab", nextTab);
    router.replace(`${pathname}?${next.toString()}`, { scroll: false });
  }

  if (!hasRole("MANAGER")) return <Card><EmptyState title="Halaman ini membutuhkan role Manager atau Admin." /></Card>;
  return (
    <>
      <PageHeader
        title={isAdmin ? "Admin & Pengaturan Model" : "Audit & Pengaturan Model"}
        description={
          isAdmin
            ? "Pengaturan model LLM Copilot, konfigurasi sistem, sumber SOP, dan jejak audit append-only."
            : "Jejak audit append-only dan pengaturan provider serta model LLM untuk AI Copilot."
        }
      />
      <div role="tablist" aria-label="Bagian admin" className="mb-4 flex gap-1 overflow-x-auto border-b border-line">
        {tabs.map(([k, l]) => (
          <button
            key={k}
            type="button"
            role="tab"
            aria-selected={tab === k}
            onClick={() => selectTab(k)}
            className={`-mb-px min-h-[44px] whitespace-nowrap border-b-2 px-3 py-2 text-sm ${
              tab === k ? "border-accent font-medium text-accent" : "border-transparent text-muted hover:text-ink"
            }`}
          >
            {l}
          </button>
        ))}
      </div>
      <div role="tabpanel">
        {tab === "system" ? <SystemAndUsers /> : tab === "model" ? <ModelSettingsPanel /> : tab === "knowledge" ? <Knowledge /> : <AuditLog />}
      </div>
    </>
  );
}
