"use client";

import { ArrowLeft } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { RiskBadge, StateBadge, StatusBadge } from "@/components/ui/badges";
import { Card, ErrorState, LoadingSkeleton, PageHeader } from "@/components/ui/basics";
import { BreakdownBarChart, TrendChart } from "@/components/ui/charts";
import { btnOutline } from "@/components/ui/controls";
import { DataTable } from "@/components/ui/DataTable";
import type { Schemas } from "@/lib/api";
import { useFilters } from "@/lib/filters";
import { formatDate, formatIDR, formatNumber } from "@/lib/format";
import { useApi } from "@/lib/useApi";

type Detail = Schemas["InventoryDetailResponse"];

function Stat({ label, value }: { label: string; value: React.ReactNode }) {
  return (
    <div className="border border-hairline bg-surface-warm/70 p-3">
      <dt className="font-mono text-[11px] uppercase tracking-[0.04em] text-ink-muted">{label}</dt>
      <dd className="font-mono tabular mt-1 text-base font-medium text-ink">{value}</dd>
    </div>
  );
}

export default function InventoryDetailPage() {
  const { warehouseId, skuId } = useParams<{ warehouseId: string; skuId: string }>();
  const { withFilters } = useFilters();
  const { data, error, loading, reload } = useApi<Detail>(
    `/inventory/${encodeURIComponent(warehouseId)}/${encodeURIComponent(skuId)}`,
  );
  const p = data?.position;

  return (
    <>
      <PageHeader
        eyebrow="Detail SKU"
        title={p ? `${p.sku_name} · ${p.warehouse_name}` : `${skuId} · ${warehouseId}`}
        description="Detail posisi stok, riwayat snapshot 30 hari, forecast 14 hari, dan inbound PO terbuka."
        actions={
          <Link href={withFilters("/inventory")} className={btnOutline}>
            <ArrowLeft aria-hidden className="h-4 w-4" /> Kembali ke Inventory
          </Link>
        }
      />
      {error && <ErrorState error={error} onRetry={reload} />}
      {loading && (
        <Card>
          <LoadingSkeleton rows={6} label="Memuat detail SKU..." />
        </Card>
      )}
      {p && (
        <Card eyebrow="Snapshot Terakhir" title="Posisi terakhir" actions={<RiskBadge status={p.risk_status} />}>
          <dl className="grid grid-cols-2 gap-3 md:grid-cols-4 xl:grid-cols-8">
            <Stat label="Snapshot" value={formatDate(p.snapshot_date)} />
            <Stat label="On-hand" value={formatNumber(p.on_hand_units)} />
            <Stat label="Available" value={formatNumber(p.available_units)} />
            <Stat label="Safety stock" value={formatNumber(p.safety_stock_units)} />
            <Stat label="Inbound 7h" value={formatNumber(p.confirmed_inbound_7d)} />
            <Stat label="Forecast 7h" value={formatNumber(p.forecast_7d)} />
            <Stat label="Proyeksi 7h" value={formatNumber(p.projected_available_7d)} />
            <Stat label="Nilai stok" value={formatIDR(p.inventory_value_idr)} />
          </dl>
          <p className="mt-3 text-xs text-ink-muted">
            Proyeksi = available + inbound terkonfirmasi dikurangi forecast 7 hari. Stock cover:{" "}
            {formatNumber(p.stock_cover_days, 1)} hari (N/A bila forecast nol).
          </p>
        </Card>
      )}
      {data && (
        <>
          <div className="mt-6 grid grid-cols-1 gap-4 lg:grid-cols-2">
            <TrendChart
              eyebrow="Histori"
              title="Riwayat stok 30 hari"
              rows={data.history}
              xKey="snapshot_date"
              series={[
                { key: "on_hand_units", label: "On-hand", color: "#1b5162" },
                { key: "available_units", label: "Available", color: "#00875c" },
                { key: "reserved_units", label: "Reserved", color: "#b76e00" },
              ]}
            />
            <BreakdownBarChart
              eyebrow="Demand Baseline"
              title="Forecast demand 14 hari"
              rows={data.forecast}
              xKey="forecast_date"
              xLabel="Tanggal"
              series={[{ key: "forecast_qty", label: "Forecast", color: "#5a6f77" }]}
              summary="Forecast sintetis (SYNTHETIC_BASELINE), bukan model peramalan tervalidasi."
            />
          </div>
          <Card className="mt-6" eyebrow="Supply Terkonfirmasi" title="Inbound PO terbuka">
            <DataTable<Schemas["InboundLine"]>
              caption="Baris PO inbound terbuka"
              rows={data.open_inbound}
              rowKey={(r) => r.po_line_id}
              emptyMessage="Tidak ada PO inbound terbuka untuk SKU ini."
              columns={[
                {
                  key: "po_id",
                  header: "PO",
                  render: (r) => (
                    <Link
                      className="font-mono text-xs text-link hover:underline"
                      href={withFilters(`/procurement/purchase-orders/${r.po_id}`)}
                    >
                      {r.po_id}
                    </Link>
                  ),
                },
                { key: "supplier_name", header: "Supplier" },
                {
                  key: "promised_receipt_date",
                  header: "Janji terima",
                  render: (r) => <span className="font-mono text-xs">{formatDate(r.promised_receipt_date)}</span>,
                },
                {
                  key: "outstanding_qty",
                  header: "Outstanding",
                  align: "right",
                  render: (r) => formatNumber(r.outstanding_qty),
                },
                { key: "line_status", header: "Status baris", render: (r) => <StateBadge status={r.line_status} /> },
                {
                  key: "confirmed",
                  header: "Dihitung di proyeksi 7h",
                  render: (r) =>
                    r.counts_as_confirmed_7d ? (
                      <StatusBadge tone="ok">Ya</StatusBadge>
                    ) : (
                      <StatusBadge tone="neutral">Tidak</StatusBadge>
                    ),
                },
              ]}
            />
          </Card>
        </>
      )}
    </>
  );
}
