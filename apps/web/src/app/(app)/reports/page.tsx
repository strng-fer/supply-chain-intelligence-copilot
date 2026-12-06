"use client";

import { Download, FilePlus2, Loader2 } from "lucide-react";
import { useState } from "react";
import { Card, EmptyState, ErrorState, PageHeader } from "@/components/ui/basics";
import { DataTable } from "@/components/ui/DataTable";
import { RecordTable } from "@/components/ui/RecordTable";
import { apiFetch, apiFetchText, ApiError, type Schemas } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useFilters } from "@/lib/filters";
import { formatDate, formatDateTime, formatNumber, formatPercent, formatValue, NA } from "@/lib/format";
import { useApi } from "@/lib/useApi";

type Report = Schemas["ReportDetail"];
type ReportKpi = Schemas["ReportKpi"];

function download(name: string, text: string, type: string) {
  const url = URL.createObjectURL(new Blob([text], { type }));
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  URL.revokeObjectURL(url);
}

function ReportPreview({ report }: { report: Report }) {
  const c = report.content;
  const [exporting, setExporting] = useState<string | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  async function exportAs(format: "md" | "csv") {
    setExporting(format);
    setError(null);
    try {
      const text = await apiFetchText(`/reports/${report.id}/export`, { query: { format } });
      download(`weekly-report-${c.period.date_from}_${c.period.date_to}.${format}`, text, format === "md" ? "text/markdown" : "text/csv");
    } catch (e) {
      setError(e instanceof ApiError ? e : new ApiError(0, "ERROR", String(e)));
    } finally {
      setExporting(null);
    }
  }
  const ex = c.exceptions as Record<string, Record<string, unknown>[] | undefined>;
  return (
    <Card title={c.title} actions={
      <span className="flex gap-2">
        {(["md", "csv"] as const).map((f) => (
          <button key={f} type="button" onClick={() => void exportAs(f)} disabled={!!exporting} className="inline-flex items-center gap-1 rounded-md border border-line px-2 py-1 text-xs hover:bg-bg disabled:opacity-50">
            {exporting === f ? <Loader2 aria-hidden className="h-3.5 w-3.5 animate-spin" /> : <Download aria-hidden className="h-3.5 w-3.5" />} Export {f.toUpperCase()}
          </button>
        ))}
      </span>
    }>
      {error && <ErrorState error={error} />}
      <dl className="grid grid-cols-2 gap-3 text-sm md:grid-cols-4">
        <div><dt className="text-xs text-muted">Periode</dt><dd>{formatDate(c.period.date_from)} – {formatDate(c.period.date_to)}</dd></div>
        <div><dt className="text-xs text-muted">Pembanding</dt><dd>{c.comparison_period ? `${formatDate(c.comparison_period.date_from)} – ${formatDate(c.comparison_period.date_to)}` : NA}</dd></div>
        <div><dt className="text-xs text-muted">Dibuat</dt><dd>{formatDateTime(c.generated_at)}</dd></div>
        <div><dt className="text-xs text-muted">Data per</dt><dd>{formatDate(c.as_of_date)}</dd></div>
      </dl>
      <p className="mt-2 text-xs text-muted">Filter: {Object.entries((c.filters ?? {}) as Record<string, unknown>).filter(([, v]) => v).map(([k, v]) => `${k}=${String(v)}`).join(", ") || "semua"}</p>
      <h3 className="mt-4 text-xs font-semibold uppercase tracking-wide text-muted">Ringkasan eksekutif</h3>
      <ul className="mt-1 list-disc space-y-1 pl-5 text-sm">{(c.summary_bullets ?? []).map((b, i) => <li key={i}>{b}</li>)}</ul>
      <h3 className="mt-4 text-xs font-semibold uppercase tracking-wide text-muted">KPI</h3>
      <DataTable<ReportKpi>
        caption="KPI laporan"
        rows={c.kpis}
        rowKey={(k) => k.key}
        columns={[
          { key: "label", header: "KPI" },
          { key: "current", header: "Periode ini", align: "right", render: (k) => (k.status === "na" ? NA : formatValue(k.current as number | null, k.unit)) },
          { key: "previous", header: "Pembanding", align: "right", render: (k) => formatValue(k.previous as number | null, k.unit) },
          { key: "abs_change", header: "Selisih", align: "right", render: (k) => (k.unit === "%" && k.abs_change !== null && k.abs_change !== undefined ? `${formatNumber(k.abs_change as number, 1)} pp` : formatValue(k.abs_change as number | null, k.unit)) },
          { key: "rel_change", header: "Perubahan relatif", align: "right", render: (k) => formatPercent(k.rel_change as number | null) },
          { key: "note", header: "Catatan", render: (k) => k.note ?? "" },
        ]}
      />
      <h3 className="mt-4 text-xs font-semibold uppercase tracking-wide text-muted">Exception utama</h3>
      <div className="mt-2 grid grid-cols-1 gap-4 lg:grid-cols-3">
        <div><p className="mb-1 text-sm font-medium">Risiko stockout</p><RecordTable caption="Risiko stockout" rows={ex.stockout_risk} columns={["sku_id", "warehouse_id", "projected_available_7d", "risk_status"]} /></div>
        <div><p className="mb-1 text-sm font-medium">Shipment terlambat</p><RecordTable caption="Shipment terlambat" rows={ex.late_shipments} columns={["shipment_id", "carrier_name", "delay_days"]} /></div>
        <div><p className="mb-1 text-sm font-medium">Supplier band Buruk</p><RecordTable caption="Supplier buruk" rows={ex.poor_suppliers} columns={["supplier_name", "otd_pct", "in_full_pct"]} /></div>
      </div>
      {!!c.follow_ups?.length && (
        <>
          <h3 className="mt-4 text-xs font-semibold uppercase tracking-wide text-muted">Tindak lanjut yang disarankan</h3>
          <ul className="mt-1 list-disc space-y-1 pl-5 text-sm">{c.follow_ups.map((x, i) => <li key={i}>{x}</li>)}</ul>
        </>
      )}
      <p className="mt-4 rounded-md bg-warning/10 p-2 text-xs text-warning">{c.disclaimer}</p>
    </Card>
  );
}

export default function ReportsPage() {
  const { hasRole } = useAuth();
  const { filters, error: filterError } = useFilters();
  const history = useApi<Schemas["ReportPage"]>(hasRole("ANALYST") ? "/reports" : null, { page_size: 20 });
  const [selected, setSelected] = useState<Report | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);

  if (!hasRole("ANALYST")) return <Card><EmptyState title="Reports membutuhkan role Analyst atau lebih tinggi." /></Card>;

  async function generate() {
    setBusy(true);
    setError(null);
    try {
      const r = await apiFetch<Report>("/reports/weekly", { method: "POST", body: { filters, compare: true } });
      setSelected(r);
      history.reload();
    } catch (e) {
      setError(e instanceof ApiError ? e : new ApiError(0, "ERROR", String(e)));
    } finally {
      setBusy(false);
    }
  }
  async function open(id: string) {
    setError(null);
    try {
      setSelected(await apiFetch<Report>(`/reports/${id}`));
    } catch (e) {
      setError(e instanceof ApiError ? e : new ApiError(0, "ERROR", String(e)));
    }
  }

  return (
    <>
      <PageHeader
        title="Reports"
        description="Weekly performance report dari kalkulasi KPI deterministik. Tanpa tanggal di filter, periode = 7 hari terakhir sampai tanggal data; periode pembanding = periode sebelumnya dengan panjang sama."
        actions={<button type="button" onClick={() => void generate()} disabled={busy || !!filterError} className="inline-flex items-center gap-1 rounded-md bg-accent px-3 py-1.5 text-sm text-white disabled:opacity-60">{busy ? <Loader2 aria-hidden className="h-4 w-4 animate-spin" /> : <FilePlus2 aria-hidden className="h-4 w-4" />} Buat weekly report</button>}
      />
      {error && <ErrorState error={error} />}
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-4">
        <Card title="Riwayat laporan" className="xl:col-span-1">
          {history.error && <ErrorState error={history.error} onRetry={history.reload} />}
          <ul className="space-y-1 text-sm">
            {(history.data?.items ?? []).map((r) => (
              <li key={r.id}>
                <button type="button" onClick={() => void open(r.id)} className={`w-full rounded-md px-2 py-1 text-left hover:bg-bg ${selected?.id === r.id ? "bg-accent/10 text-accent" : ""}`}>
                  {formatDate(r.period_from)} – {formatDate(r.period_to)}
                  <span className="block text-xs text-muted">{formatDateTime(r.created_at)}</span>
                </button>
              </li>
            ))}
          </ul>
          {history.data && history.data.items.length === 0 && <p className="text-sm text-muted">Belum ada laporan.</p>}
        </Card>
        <div className="xl:col-span-3">{selected ? <ReportPreview report={selected} /> : <Card><EmptyState title="Pilih atau buat laporan." /></Card>}</div>
      </div>
    </>
  );
}
