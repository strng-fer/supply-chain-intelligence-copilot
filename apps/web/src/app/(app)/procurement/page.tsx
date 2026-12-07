"use client";

import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { ScoreBadge, StateBadge, StatusBadge } from "@/components/ui/badges";
import { Card, ErrorState, PageHeader } from "@/components/ui/basics";
import { CheckboxField, KpiGrid, SelectField } from "@/components/ui/controls";
import { DataTable } from "@/components/ui/DataTable";
import { KpiCard } from "@/components/ui/KpiCard";
import type { Schemas } from "@/lib/api";
import { useFilters } from "@/lib/filters";
import { formatDate, formatNumber, formatPercent } from "@/lib/format";
import { useMeta } from "@/lib/meta";
import { useApi } from "@/lib/useApi";
import { useListParams } from "@/lib/useListParams";

type Summary = Schemas["ProcurementSummaryResponse"];
type PoPage = Schemas["PurchaseOrderPage"];
type Scorecard = Schemas["ScorecardResponse"];
const EXTRA = ["status", "supplier_id", "overdue_only"] as const;
const PO_STATUSES = ["APPROVED", "IN_TRANSIT", "PARTIALLY_RECEIVED", "RECEIVED", "OVERDUE", "CANCELLED"];

function PurchaseOrders() {
  const { filters, withFilters, error: filterError } = useFilters();
  const { meta } = useMeta();
  const list = useListParams(EXTRA, "promised_receipt_date", "desc");
  const pos = useApi<PoPage>(filterError ? null : "/procurement/purchase-orders", { ...filters, ...list.query });
  return (
    <Card eyebrow="Penerimaan Barang" title="Purchase order">
      <div className="mb-4 flex flex-wrap items-end gap-3">
        <SelectField
          label="Status PO"
          value={list.extras.status}
          onChange={(v) => list.setExtra("status", v)}
          options={PO_STATUSES.map((s) => ({ value: s, label: s.replace(/_/g, " ") }))}
        />
        <SelectField
          label="Supplier"
          value={list.extras.supplier_id}
          onChange={(v) => list.setExtra("supplier_id", v)}
          options={(meta?.suppliers ?? []).map((s) => ({ value: s.id, label: s.name }))}
        />
        <CheckboxField
          label="Hanya overdue"
          checked={list.extras.overdue_only === "true"}
          onChange={(v) => list.setExtra("overdue_only", v ? "true" : null)}
        />
      </div>
      <DataTable<Schemas["PurchaseOrderRow"]>
        caption="Tabel purchase order"
        loading={pos.loading}
        error={pos.error}
        onRetry={pos.reload}
        rows={pos.data?.items}
        rowKey={(r) => r.po_id}
        total={pos.data?.total}
        page={list.page}
        pageSize={pos.data?.page_size}
        sort={list.sort}
        order={list.order}
        onSortChange={list.setSort}
        onPageChange={list.setPage}
        columns={[
          {
            key: "po_id",
            header: "PO",
            sortable: true,
            render: (r) => (
              <Link
                className="font-mono text-xs text-link hover:underline"
                href={withFilters(`/procurement/purchase-orders/${r.po_id}`)}
              >
                {r.po_id}
              </Link>
            ),
          },
          { key: "supplier_name", header: "Supplier", sortable: true },
          {
            key: "warehouse_id",
            header: "Warehouse",
            sortable: true,
            render: (r) => <span className="font-mono text-xs">{r.warehouse_id}</span>,
          },
          {
            key: "created_date",
            header: "Dibuat",
            sortable: true,
            render: (r) => <span className="font-mono text-xs">{formatDate(r.created_date)}</span>,
          },
          {
            key: "promised_receipt_date",
            header: "Janji terima",
            sortable: true,
            render: (r) => <span className="font-mono text-xs">{formatDate(r.promised_receipt_date)}</span>,
          },
          { key: "line_count", header: "Baris", align: "right", sortable: true, render: (r) => formatNumber(r.line_count) },
          {
            key: "ordered_qty",
            header: "Dipesan",
            align: "right",
            sortable: true,
            render: (r) => formatNumber(r.ordered_qty),
          },
          {
            key: "received_qty",
            header: "Diterima",
            align: "right",
            sortable: true,
            render: (r) => formatNumber(r.received_qty),
          },
          {
            key: "outstanding_qty",
            header: "Outstanding",
            align: "right",
            sortable: true,
            render: (r) => formatNumber(r.outstanding_qty),
          },
          {
            key: "status",
            header: "Status",
            sortable: true,
            render: (r) => (
              <span className="flex items-center gap-1.5">
                <StateBadge status={r.status} />
                {r.is_overdue && <StatusBadge tone="critical">Overdue</StatusBadge>}
              </span>
            ),
          },
        ]}
      />
    </Card>
  );
}

function SupplierScorecard() {
  const { filters, error: filterError } = useFilters();
  const sc = useApi<Scorecard>(filterError ? null : "/suppliers/scorecard", filters);
  const t = (sc.data?.thresholds ?? {}) as Record<string, { otd_pct_min?: number; in_full_pct_min?: number } | string>;
  const band = (k: string, f: "otd_pct_min" | "in_full_pct_min", fallback: number) => {
    const v = t[k];
    return typeof v === "object" && v?.[f] !== undefined ? v[f] : fallback;
  };
  return (
    <Card eyebrow="Evaluasi Pemasok" title="Supplier scorecard">
      <DataTable<Schemas["SupplierScoreRow"]>
        caption="Scorecard supplier"
        loading={sc.loading}
        error={sc.error}
        onRetry={sc.reload}
        rows={sc.data?.items}
        rowKey={(r) => r.supplier_id}
        columns={[
          { key: "supplier_name", header: "Supplier (fiktif)" },
          {
            key: "supplier_category",
            header: "Kategori",
            render: (r) => (r.supplier_category ?? "").replace(/_/g, " "),
          },
          { key: "po_count", header: "PO", align: "right", render: (r) => formatNumber(r.po_count) },
          {
            key: "otd",
            header: "OTD",
            align: "right",
            render: (r) => `${formatPercent(r.otd_pct)} (${formatNumber(r.on_time_lines)}/${formatNumber(r.eligible_lines)})`,
          },
          {
            key: "in_full",
            header: "In-full",
            align: "right",
            render: (r) =>
              `${formatPercent(r.in_full_pct)} (${formatNumber(r.in_full_lines)}/${formatNumber(r.eligible_lines)})`,
          },
          {
            key: "avg_lead_time_variance_days",
            header: "Var. lead time (hari)",
            align: "right",
            render: (r) => formatNumber(r.avg_lead_time_variance_days, 1),
          },
          {
            key: "avg_delay_days",
            header: "Rata-rata telat (hari)",
            align: "right",
            render: (r) => formatNumber(r.avg_delay_days, 1),
          },
          {
            key: "short_receipt_qty",
            header: "Qty kurang terima",
            align: "right",
            render: (r) => formatNumber(r.short_receipt_qty),
          },
          { key: "score_band", header: "Band", render: (r) => <ScoreBadge band={r.score_band} /> },
        ]}
      />
      <div className="mt-4 space-y-1 border-t border-hairline pt-3 text-xs text-ink-muted">
        <p>
          Populasi: {formatNumber(sc.data?.population?.eligible_lines)} baris PO eligible (sudah diterima atau sudah
          lewat janji; cancelled dikecualikan).
        </p>
        <p>
          Band: Baik bila OTD ≥ {band("GOOD", "otd_pct_min", 90)}% dan in-full ≥{" "}
          {band("GOOD", "in_full_pct_min", 95)}%; Pantau bila OTD ≥ {band("WATCH", "otd_pct_min", 75)}% dan in-full ≥{" "}
          {band("WATCH", "in_full_pct_min", 85)}%; selain itu Buruk.
        </p>
        <p>Scorecard adalah alat prioritas pada data sintetis, bukan penilaian vendor nyata.</p>
      </div>
    </Card>
  );
}

export default function ProcurementPage() {
  const { filters, error: filterError } = useFilters();
  const summary = useApi<Summary>(filterError ? null : "/procurement/summary", filters);
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const tab = params.get("tab") === "scorecard" ? "scorecard" : "po";
  const k = summary.data?.kpis;
  const setTab = (t: string) => {
    const next = new URLSearchParams(params.toString());
    if (t === "po") next.delete("tab");
    else next.set("tab", t);
    router.replace(`${pathname}?${next.toString()}`, { scroll: false });
  };

  return (
    <>
      <PageHeader
        eyebrow="Procurement & Supplier"
        title="Procurement & Supplier"
        description="Status PO, keterlambatan penerimaan, short receipt, dan performa supplier. OTD dan in-full ditampilkan terpisah."
      />
      {summary.error && (
        <div className="mb-4">
          <ErrorState error={summary.error} onRetry={summary.reload} />
        </div>
      )}
      <KpiGrid>
        <KpiCard loading={summary.loading} kpi={k?.open_pos} />
        <KpiCard loading={summary.loading} kpi={k?.overdue_pos} />
        <KpiCard loading={summary.loading} kpi={k?.in_transit_pos} />
        <KpiCard loading={summary.loading} kpi={k?.short_received_lines} />
        <KpiCard loading={summary.loading} kpi={k?.supplier_otd} />
        <KpiCard loading={summary.loading} kpi={k?.avg_lead_time_variance_days} />
      </KpiGrid>
      <div className="mt-6">
        <div
          role="tablist"
          aria-label="Bagian procurement"
          data-surface="dark"
          className="inline-flex flex-wrap gap-1.5 bg-navy-deep p-1.5"
        >
          {[
            ["po", "Purchase order"],
            ["scorecard", "Supplier scorecard"],
          ].map(([key, label]) => (
            <button
              key={key}
              role="tab"
              type="button"
              aria-selected={tab === key}
              onClick={() => setTab(key)}
              className={`min-h-[40px] rounded-[20px] px-4 py-2 text-sm transition-colors ${
                tab === key
                  ? "bg-canvas font-bold text-ink"
                  : "bg-navy-pill font-medium text-white hover:bg-navy-panel"
              }`}
            >
              {label}
            </button>
          ))}
        </div>
      </div>
      <div className="mt-4" role="tabpanel">
        {tab === "po" ? <PurchaseOrders /> : <SupplierScorecard />}
      </div>
    </>
  );
}
