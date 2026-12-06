"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { RiskBadge, StateBadge, StatusBadge } from "@/components/ui/badges";
import { Card, ErrorState, LoadingSkeleton, PageHeader } from "@/components/ui/basics";
import { BreakdownBarChart, TrendChart } from "@/components/ui/charts";
import { DataTable } from "@/components/ui/DataTable";
import type { Schemas } from "@/lib/api";
import { useFilters } from "@/lib/filters";
import { formatDate, formatIDR, formatNumber } from "@/lib/format";
import { useApi } from "@/lib/useApi";

type Detail = Schemas["InventoryDetailResponse"];

function Stat({ label, value }: { label: string; value: React.ReactNode }) {
  return (
    <div>
      <dt className="text-xs text-muted">{label}</dt>
      <dd className="tabular text-base font-semibold">{value}</dd>
    </div>
  );
}

export default function InventoryDetailPage() {
  const { warehouseId, skuId } = useParams<{ warehouseId: string; skuId: string }>();
  const { withFilters } = useFilters();
  const { data, error, loading, reload } = useApi<Detail>(`/inventory/${encodeURIComponent(warehouseId)}/${encodeURIComponent(skuId)}`);
  const p = data?.position;

  return (
    <>
      <PageHeader
        title={p ? `${p.sku_name} · ${p.warehouse_name}` : `${skuId} · ${warehouseId}`}
        description="Detail posisi stok, riwayat snapshot 30 hari, forecast 14 hari, dan inbound PO terbuka."
        actions={<Link href={withFilters("/inventory")} className="text-sm text-accent">← Kembali ke Inventory</Link>}
      />
      {error && <ErrorState error={error} onRetry={reload} />}
      {loading && <LoadingSkeleton rows={6} />}
      {p && (
        <Card title="Posisi terakhir" actions={<RiskBadge status={p.risk_status} />}>
          <dl className="grid grid-cols-2 gap-4 md:grid-cols-4 xl:grid-cols-8">
            <Stat label="Snapshot" value={formatDate(p.snapshot_date)} />
            <Stat label="On-hand" value={formatNumber(p.on_hand_units)} />
            <Stat label="Available" value={formatNumber(p.available_units)} />
            <Stat label="Safety stock" value={formatNumber(p.safety_stock_units)} />
            <Stat label="Inbound terkonfirmasi 7h" value={formatNumber(p.confirmed_inbound_7d)} />
            <Stat label="Forecast 7h" value={formatNumber(p.forecast_7d)} />
            <Stat label="Proyeksi 7h" value={formatNumber(p.projected_available_7d)} />
            <Stat label="Nilai inventory" value={formatIDR(p.inventory_value_idr)} />
          </dl>
          <p className="mt-3 text-xs text-muted">Proyeksi = available + inbound terkonfirmasi − forecast 7 hari. Stock cover: {formatNumber(p.stock_cover_days, 1)} hari (N/A bila forecast nol).</p>
        </Card>
      )}
      {data && (
        <>
          <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-2">
            <TrendChart title="Riwayat stok 30 hari" rows={data.history} xKey="snapshot_date" series={[{ key: "on_hand_units", label: "On-hand", color: "#315EFB" }, { key: "available_units", label: "Available", color: "#18845B" }, { key: "reserved_units", label: "Reserved", color: "#B7791F" }]} />
            <BreakdownBarChart title="Forecast demand 14 hari" rows={data.forecast} xKey="forecast_date" xLabel="Tanggal" series={[{ key: "forecast_qty", label: "Forecast", color: "#667085" }]} summary="Forecast sintetis (SYNTHETIC_BASELINE), bukan model peramalan tervalidasi." />
          </div>
          <Card className="mt-4" title="Inbound PO terbuka">
            <DataTable<Schemas["InboundLine"]>
              caption="Baris PO inbound terbuka"
              rows={data.open_inbound}
              rowKey={(r) => r.po_line_id}
              emptyMessage="Tidak ada PO inbound terbuka untuk SKU ini."
              columns={[
                { key: "po_id", header: "PO", render: (r) => <Link className="text-accent hover:underline" href={withFilters(`/procurement/purchase-orders/${r.po_id}`)}>{r.po_id}</Link> },
                { key: "supplier_name", header: "Supplier" },
                { key: "promised_receipt_date", header: "Janji terima", render: (r) => formatDate(r.promised_receipt_date) },
                { key: "outstanding_qty", header: "Outstanding", align: "right", render: (r) => formatNumber(r.outstanding_qty) },
                { key: "line_status", header: "Status baris", render: (r) => <StateBadge status={r.line_status} /> },
                { key: "confirmed", header: "Dihitung di proyeksi 7h", render: (r) => (r.counts_as_confirmed_7d ? <StatusBadge tone="ok">Ya</StatusBadge> : <StatusBadge tone="neutral">Tidak</StatusBadge>) },
              ]}
            />
          </Card>
        </>
      )}
    </>
  );
}
