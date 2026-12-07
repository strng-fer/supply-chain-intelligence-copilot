"use client";

import Link from "next/link";
import { RiskBadge } from "@/components/ui/badges";
import { Card, PageHeader } from "@/components/ui/basics";
import { inputCls, KpiGrid, SelectField } from "@/components/ui/controls";
import { DataTable } from "@/components/ui/DataTable";
import { KpiCard } from "@/components/ui/KpiCard";
import type { Schemas } from "@/lib/api";
import { useFilters } from "@/lib/filters";
import { formatDate, formatNumber } from "@/lib/format";
import { useApi } from "@/lib/useApi";
import { useListParams } from "@/lib/useListParams";

type Page = Schemas["InventoryRiskPage"];
type Row = Schemas["InventoryRiskRow"];
const EXTRA = ["risk_status", "q"] as const;
const n = (v: number | null | undefined) => formatNumber(v);

export default function InventoryPage() {
  const { filters, withFilters, error: filterError } = useFilters();
  const list = useListParams(EXTRA, "risk", "asc");
  const { data, error, loading, reload } = useApi<Page>(filterError ? null : "/inventory/risks", {
    ...filters,
    ...list.query,
  });
  const s = data?.summary;

  return (
    <>
      <PageHeader
        eyebrow="Inventory Risk"
        title="Inventory"
        description="Posisi stok per SKU dan warehouse pada tanggal data terakhir, dan proyeksi 7 hari (stok tersedia + inbound PO terkonfirmasi dikurangi forecast)."
      />
      <KpiGrid>
        <KpiCard loading={loading} kpi={s?.on_hand_units} />
        <KpiCard loading={loading} kpi={s?.reserved_units} />
        <KpiCard loading={loading} kpi={s?.available_units} />
        <KpiCard loading={loading} kpi={s?.inbound_7d_units} />
        <KpiCard loading={loading} kpi={s?.inventory_value_idr} />
        <KpiCard
          loading={loading}
          kpi={s?.stockout_risk_count}
          href={withFilters("/inventory?risk_status=CRITICAL")}
        />
      </KpiGrid>
      <Card className="mt-6" eyebrow="Proyeksi 7 Hari" title="Risiko stok 7 hari">
        <div className="mb-4 flex flex-wrap items-end gap-3">
          <SelectField
            label="Status risiko"
            value={list.extras.risk_status}
            onChange={(v) => list.setExtra("risk_status", v)}
            options={[
              { value: "CRITICAL", label: "Kritis" },
              { value: "AT_RISK", label: "Berisiko" },
              { value: "OK", label: "Aman" },
            ]}
          />
          <label className="flex flex-col gap-1 font-mono text-[11px] uppercase tracking-[0.04em] text-navy-teal">
            Cari SKU
            <input
              type="search"
              className={`${inputCls} font-sans normal-case tracking-normal`}
              defaultValue={list.extras.q ?? ""}
              placeholder="ID atau nama SKU"
              onKeyDown={(e) => {
                if (e.key === "Enter") list.setExtra("q", (e.target as HTMLInputElement).value.trim() || null);
              }}
              onBlur={(e) => list.setExtra("q", e.target.value.trim() || null)}
            />
          </label>
        </div>
        <DataTable<Row>
          caption="Tabel risiko inventory"
          loading={loading}
          error={error}
          onRetry={reload}
          rows={data?.items}
          rowKey={(r) => `${r.warehouse_id}-${r.sku_id}`}
          total={data?.total}
          page={list.page}
          pageSize={data?.page_size}
          sort={list.sort}
          order={list.order}
          onSortChange={list.setSort}
          onPageChange={list.setPage}
          columns={[
            {
              key: "sku_id",
              header: "SKU",
              sortable: true,
              render: (r) => (
                <Link
                  className="font-mono text-xs text-link hover:underline"
                  href={withFilters(`/inventory/${r.warehouse_id}/${r.sku_id}`)}
                >
                  {r.sku_id}
                </Link>
              ),
            },
            { key: "sku_name", header: "Produk", sortable: true },
            { key: "category", header: "Kategori", sortable: true, render: (r) => r.category.replace(/_/g, " ") },
            { key: "warehouse_id", header: "Warehouse", sortable: true, render: (r) => r.warehouse_name },
            { key: "on_hand_units", header: "On-hand", align: "right", sortable: true, render: (r) => n(r.on_hand_units) },
            { key: "reserved_units", header: "Reserved", align: "right", render: (r) => n(r.reserved_units) },
            {
              key: "available_units",
              header: "Available",
              align: "right",
              sortable: true,
              render: (r) => n(r.available_units),
            },
            {
              key: "safety_stock_units",
              header: "Safety stock",
              align: "right",
              render: (r) => n(r.safety_stock_units),
            },
            {
              key: "avg_daily_forecast",
              header: "Forecast/hari",
              align: "right",
              render: (r) => formatNumber(r.avg_daily_forecast, 1),
            },
            {
              key: "stock_cover_days",
              header: "Stock cover (hari)",
              align: "right",
              sortable: true,
              render: (r) => formatNumber(r.stock_cover_days, 1),
            },
            {
              key: "confirmed_inbound_7d",
              header: "Inbound 7h",
              align: "right",
              render: (r) => n(r.confirmed_inbound_7d),
            },
            {
              key: "projected_available_7d",
              header: "Proyeksi 7h",
              align: "right",
              sortable: true,
              render: (r) => n(r.projected_available_7d),
            },
            { key: "risk", header: "Status", sortable: true, render: (r) => <RiskBadge status={r.risk_status} /> },
            {
              key: "snapshot_date",
              header: "Snapshot",
              render: (r) => <span className="font-mono text-xs">{formatDate(r.snapshot_date)}</span>,
            },
          ]}
        />
        <p className="mt-3 text-xs text-ink-muted">
          Risiko selalu dihitung pada tanggal data terakhir; filter tanggal tidak mengubah tabel ini. Inbound hanya
          baris PO OPEN/IN_TRANSIT/PARTIAL yang dijanjikan dalam 7 hari.
        </p>
      </Card>
    </>
  );
}
