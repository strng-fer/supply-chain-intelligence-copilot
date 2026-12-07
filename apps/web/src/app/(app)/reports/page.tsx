"use client";

import { Download, FileDown, FilePlus2, Loader2 } from "lucide-react";
import { useState } from "react";
import { Card, EmptyState, ErrorState, LoadingSkeleton, PageHeader } from "@/components/ui/basics";
import { btnDark, btnOutline, btnPrimary } from "@/components/ui/controls";
import { DataTable } from "@/components/ui/DataTable";
import { RecordTable } from "@/components/ui/RecordTable";
import { apiFetch, apiFetchBlob, ApiError, type Schemas } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useFilters } from "@/lib/filters";
import { formatDate, formatDateTime, formatNumber, formatPercent, formatValue, NA } from "@/lib/format";
import { useApi } from "@/lib/useApi";

type Report = Schemas["ReportDetail"];
type ReportKpi = Schemas["ReportKpi"];
type ExportFormat = "pdf" | "md" | "csv";

function downloadBlob(name: string, blob: Blob) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

async function downloadReportExport(reportId: string, format: ExportFormat, fallbackName: string) {
  const { blob, filename } = await apiFetchBlob(`/reports/${reportId}/export`, { query: { format } });
  downloadBlob(filename ?? fallbackName, blob);
}

function ReportPreview({ report }: { report: Report }) {
  const c = report.content;
  const [exporting, setExporting] = useState<ExportFormat | null>(null);
  const [error, setError] = useState<ApiError | null>(null);

  async function exportAs(format: ExportFormat) {
    setExporting(format);
    setError(null);
    try {
      await downloadReportExport(
        report.id,
        format,
        `weekly-report-${c.period.date_from}_${c.period.date_to}.${format}`,
      );
    } catch (e) {
      setError(e instanceof ApiError ? e : new ApiError(0, "ERROR", String(e)));
    } finally {
      setExporting(null);
    }
  }

  const ex = c.exceptions as Record<string, Record<string, unknown>[] | undefined>;
  return (
    <Card
      variant="elevated"
      eyebrow="Pratinjau Laporan"
      title={c.title}
      actions={
        <div className="flex flex-wrap gap-2">
          {(["pdf", "md", "csv"] as const).map((f) => (
            <button
              key={f}
              type="button"
              onClick={() => void exportAs(f)}
              disabled={!!exporting}
              className={f === "pdf" ? btnDark : btnOutline}
            >
              {exporting === f ? (
                <Loader2 aria-hidden className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <Download aria-hidden className="h-3.5 w-3.5" />
              )}{" "}
              Export {f.toUpperCase()}
            </button>
          ))}
        </div>
      }
    >
      {error && (
        <div className="mb-3">
          <ErrorState error={error} />
        </div>
      )}
      <dl className="grid grid-cols-1 gap-3 text-sm sm:grid-cols-2 md:grid-cols-4">
        <div className="border border-hairline bg-surface-warm/70 p-3">
          <dt className="font-mono text-[11px] uppercase tracking-[0.04em] text-ink-muted">Periode</dt>
          <dd className="font-mono tabular mt-1 text-sm font-medium text-ink">
            {formatDate(c.period.date_from)} - {formatDate(c.period.date_to)}
          </dd>
        </div>
        <div className="border border-hairline bg-surface-warm/70 p-3">
          <dt className="font-mono text-[11px] uppercase tracking-[0.04em] text-ink-muted">Pembanding</dt>
          <dd className="font-mono tabular mt-1 text-sm font-medium text-ink">
            {c.comparison_period
              ? `${formatDate(c.comparison_period.date_from)} - ${formatDate(c.comparison_period.date_to)}`
              : NA}
          </dd>
        </div>
        <div className="border border-hairline bg-surface-warm/70 p-3">
          <dt className="font-mono text-[11px] uppercase tracking-[0.04em] text-ink-muted">Dibuat</dt>
          <dd className="font-mono tabular mt-1 text-sm font-medium text-ink">{formatDateTime(c.generated_at)}</dd>
        </div>
        <div className="border border-hairline bg-surface-warm/70 p-3">
          <dt className="font-mono text-[11px] uppercase tracking-[0.04em] text-ink-muted">Data per</dt>
          <dd className="font-mono tabular mt-1 text-sm font-medium text-ink">{formatDate(c.as_of_date)}</dd>
        </div>
      </dl>
      <p className="mt-3 font-mono text-xs text-ink-muted">
        Filter:{" "}
        {Object.entries((c.filters ?? {}) as Record<string, unknown>)
          .filter(([, v]) => v)
          .map(([k, v]) => `${k}=${String(v)}`)
          .join(", ") || "semua"}
      </p>
      <h3 className="mt-5 border-b border-hairline pb-1 font-mono text-[11px] font-medium uppercase tracking-[0.06em] text-navy-teal">
        Ringkasan eksekutif
      </h3>
      <ul className="mt-2 list-disc space-y-1.5 pl-5 text-sm leading-relaxed text-ink">
        {(c.summary_bullets ?? []).map((b, i) => (
          <li key={i}>{b}</li>
        ))}
      </ul>
      <h3 className="mt-5 mb-2 border-b border-hairline pb-1 font-mono text-[11px] font-medium uppercase tracking-[0.06em] text-navy-teal">
        KPI
      </h3>
      <DataTable<ReportKpi>
        caption="KPI laporan"
        rows={c.kpis}
        rowKey={(k) => k.key}
        columns={[
          { key: "label", header: "KPI" },
          {
            key: "current",
            header: "Periode ini",
            align: "right",
            render: (k) => (k.status === "na" ? NA : formatValue(k.current as number | null, k.unit)),
          },
          {
            key: "previous",
            header: "Pembanding",
            align: "right",
            render: (k) => formatValue(k.previous as number | null, k.unit),
          },
          {
            key: "abs_change",
            header: "Selisih",
            align: "right",
            render: (k) =>
              k.unit === "%" && k.abs_change !== null && k.abs_change !== undefined
                ? `${formatNumber(k.abs_change as number, 1)} pp`
                : formatValue(k.abs_change as number | null, k.unit),
          },
          {
            key: "rel_change",
            header: "Perubahan relatif",
            align: "right",
            render: (k) => formatPercent(k.rel_change as number | null),
          },
          { key: "note", header: "Catatan", render: (k) => k.note ?? "" },
        ]}
      />
      <h3 className="mt-5 border-b border-hairline pb-1 font-mono text-[11px] font-medium uppercase tracking-[0.06em] text-navy-teal">
        Exception utama
      </h3>
      <div className="mt-3 grid grid-cols-1 gap-4 lg:grid-cols-3">
        <div>
          <p className="mb-1.5 text-sm font-medium text-ink">Risiko stockout</p>
          <RecordTable
            caption="Risiko stockout"
            rows={ex.stockout_risk}
            columns={["sku_id", "warehouse_id", "projected_available_7d", "risk_status"]}
          />
        </div>
        <div>
          <p className="mb-1.5 text-sm font-medium text-ink">Shipment terlambat</p>
          <RecordTable
            caption="Shipment terlambat"
            rows={ex.late_shipments}
            columns={["shipment_id", "carrier_name", "delay_days"]}
          />
        </div>
        <div>
          <p className="mb-1.5 text-sm font-medium text-ink">Supplier band Buruk</p>
          <RecordTable
            caption="Supplier buruk"
            rows={ex.poor_suppliers}
            columns={["supplier_name", "otd_pct", "in_full_pct"]}
          />
        </div>
      </div>
      {!!c.follow_ups?.length && (
        <>
          <h3 className="mt-5 border-b border-hairline pb-1 font-mono text-[11px] font-medium uppercase tracking-[0.06em] text-navy-teal">
            Tindak lanjut yang disarankan
          </h3>
          <ul className="mt-2 list-disc space-y-1.5 pl-5 text-sm leading-relaxed text-ink">
            {c.follow_ups.map((x, i) => (
              <li key={i}>{x}</li>
            ))}
          </ul>
        </>
      )}
      <p className="mt-5 border border-[#e5be67] border-l-[3px] border-l-[#925600] bg-[#fef7e8] p-3 font-mono text-xs text-[#925600]">
        {c.disclaimer}
      </p>
    </Card>
  );
}

export default function ReportsPage() {
  const { hasRole } = useAuth();
  const { filters, error: filterError } = useFilters();
  const history = useApi<Schemas["ReportPage"]>(hasRole("ANALYST") ? "/reports" : null, { page_size: 20 });
  const [selected, setSelected] = useState<Report | null>(null);
  const [busyAction, setBusyAction] = useState<"create" | "pdf" | null>(null);
  const [exportingHistoryId, setExportingHistoryId] = useState<string | null>(null);
  const [error, setError] = useState<ApiError | null>(null);

  if (!hasRole("ANALYST")) {
    return (
      <Card>
        <EmptyState title="Reports membutuhkan role Analyst atau lebih tinggi." />
      </Card>
    );
  }

  const busy = busyAction !== null;

  async function generate() {
    setBusyAction("create");
    setError(null);
    try {
      const r = await apiFetch<Report>("/reports/weekly", { method: "POST", body: { filters, compare: true } });
      setSelected(r);
      history.reload();
    } catch (e) {
      setError(e instanceof ApiError ? e : new ApiError(0, "ERROR", String(e)));
    } finally {
      setBusyAction(null);
    }
  }

  async function generateAndExportPdf() {
    setBusyAction("pdf");
    setError(null);
    try {
      const { blob, filename, headers } = await apiFetchBlob("/reports/weekly/pdf", {
        method: "POST",
        body: { filters, compare: true },
      });
      downloadBlob(filename ?? "weekly-report.pdf", blob);
      history.reload();
      const reportId = headers.get("x-report-id");
      if (reportId) {
        try {
          setSelected(await apiFetch<Report>(`/reports/${reportId}`));
        } catch {
          // PDF download already succeeded; ignore transient preview refresh failures.
        }
      }
    } catch (e) {
      setError(e instanceof ApiError ? e : new ApiError(0, "ERROR", String(e)));
    } finally {
      setBusyAction(null);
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

  async function exportHistoryPdf(id: string, periodTo: string) {
    setExportingHistoryId(id);
    setError(null);
    try {
      await downloadReportExport(id, "pdf", `weekly-report-${periodTo}-${id.slice(0, 8)}.pdf`);
    } catch (e) {
      setError(e instanceof ApiError ? e : new ApiError(0, "ERROR", String(e)));
    } finally {
      setExportingHistoryId(null);
    }
  }

  return (
    <>
      <PageHeader
        eyebrow="Weekly Reporting"
        title="Reports"
        description="Weekly performance report dari kalkulasi KPI deterministik. Tanpa tanggal di filter, periode = 7 hari terakhir sampai tanggal data; periode pembanding = periode sebelumnya dengan panjang sama."
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <button type="button" onClick={() => void generate()} disabled={busy || !!filterError} className={btnOutline}>
              {busyAction === "create" ? (
                <Loader2 aria-hidden className="h-4 w-4 animate-spin" />
              ) : (
                <FilePlus2 aria-hidden className="h-4 w-4" />
              )}{" "}
              Buat weekly report
            </button>
            <button
              type="button"
              onClick={() => void generateAndExportPdf()}
              disabled={busy || !!filterError}
              className={btnPrimary}
            >
              {busyAction === "pdf" ? (
                <Loader2 aria-hidden className="h-4 w-4 animate-spin" />
              ) : (
                <FileDown aria-hidden className="h-4 w-4" />
              )}{" "}
              Buat &amp; Export PDF
            </button>
          </div>
        }
      />
      {error && (
        <div className="mb-4">
          <ErrorState error={error} />
        </div>
      )}
      <div className="grid grid-cols-1 gap-5 xl:grid-cols-4">
        <Card eyebrow="Arsip" title="Riwayat laporan" className="xl:col-span-1">
          {history.error && <ErrorState error={history.error} onRetry={history.reload} />}
          {history.loading && <LoadingSkeleton rows={4} />}
          <ul className="space-y-1 text-sm">
            {(history.data?.items ?? []).map((r) => (
              <li key={r.id}>
                <div className="flex items-stretch gap-1">
                  <button
                    type="button"
                    onClick={() => void open(r.id)}
                    className={`min-h-[44px] min-w-0 flex-1 rounded-none border-l-[3px] px-3 py-2 text-left transition-colors ${
                      selected?.id === r.id
                        ? "border-primary bg-surface-warm font-medium text-ink"
                        : "border-transparent text-ink hover:bg-surface-warm/60"
                    }`}
                  >
                    <span className="block truncate font-mono text-xs">
                      {formatDate(r.period_from)} - {formatDate(r.period_to)}
                    </span>
                    <span className="mt-0.5 block font-mono text-[11px] text-ink-muted">
                      {formatDateTime(r.created_at)}
                    </span>
                  </button>
                  <button
                    type="button"
                    aria-label={`Export PDF ${r.title}`}
                    title="Export PDF"
                    disabled={exportingHistoryId === r.id}
                    onClick={() => void exportHistoryPdf(r.id, r.period_to)}
                    className="inline-flex min-h-[44px] min-w-[44px] shrink-0 items-center justify-center rounded-none border border-input-border bg-canvas text-ink-muted transition-colors hover:bg-surface-warm hover:text-ink disabled:cursor-not-allowed disabled:opacity-50"
                  >
                    {exportingHistoryId === r.id ? (
                      <Loader2 aria-hidden className="h-3.5 w-3.5 animate-spin" />
                    ) : (
                      <Download aria-hidden className="h-3.5 w-3.5" />
                    )}
                  </button>
                </div>
              </li>
            ))}
          </ul>
          {history.data && history.data.items.length === 0 && (
            <p className="text-sm text-ink-muted">Belum ada laporan.</p>
          )}
        </Card>
        <div className="xl:col-span-3">
          {selected ? (
            <ReportPreview report={selected} />
          ) : (
            <Card>
              <EmptyState title="Pilih atau buat laporan." />
            </Card>
          )}
        </div>
      </div>
    </>
  );
}
