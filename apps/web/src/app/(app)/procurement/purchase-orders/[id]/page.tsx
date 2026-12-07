"use client";

import { ArrowLeft } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { StateBadge, StatusBadge } from "@/components/ui/badges";
import { Card, ErrorState, LoadingSkeleton, PageHeader } from "@/components/ui/basics";
import { btnOutline } from "@/components/ui/controls";
import { DataTable } from "@/components/ui/DataTable";
import type { Schemas } from "@/lib/api";
import { useFilters } from "@/lib/filters";
import { formatDate, formatIDR, formatNumber } from "@/lib/format";
import { useApi } from "@/lib/useApi";

type Detail = Schemas["PurchaseOrderDetailResponse"];

function StatCell({ label, value, mono = false }: { label: string; value: React.ReactNode; mono?: boolean }) {
  return (
    <div className="border border-hairline bg-surface-warm/70 p-3">
      <dt className="font-mono text-[11px] uppercase tracking-[0.04em] text-ink-muted">{label}</dt>
      <dd className={`mt-1 text-sm font-medium text-ink ${mono ? "font-mono tabular" : ""}`}>{value ?? "-"}</dd>
    </div>
  );
}

export default function PurchaseOrderDetailPage() {
  const { id } = useParams<{ id: string }>();
  const { withFilters } = useFilters();
  const { data, error, loading, reload } = useApi<Detail>(
    `/procurement/purchase-orders/${encodeURIComponent(id)}`,
  );
  const po = data?.purchase_order;
  const totals = data?.totals;

  return (
    <>
      <PageHeader
        eyebrow="Purchase Order"
        title={`PO ${id}`}
        description={
          po
            ? `Detail penerimaan purchase order dari ${po.supplier_name} menuju ${po.warehouse_name}.`
            : "Detail header, total kuantitas, dan baris item purchase order."
        }
        actions={
          <Link href={withFilters("/procurement")} className={btnOutline}>
            <ArrowLeft aria-hidden className="h-4 w-4" /> Kembali ke Procurement
          </Link>
        }
      />
      {error && <ErrorState error={error} onRetry={reload} />}
      {loading && (
        <Card>
          <LoadingSkeleton rows={6} label="Memuat detail purchase order..." />
        </Card>
      )}
      {po && totals && data && (
        <div className="space-y-5">
          <Card eyebrow="Header PO" title="Ringkasan PO" actions={<StateBadge status={po.status} />}>
            <dl className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
              <StatCell label="Supplier" value={po.supplier_name} />
              <StatCell label="Kategori supplier" value={po.supplier_category.replace(/_/g, " ")} />
              <StatCell label="Warehouse tujuan" value={po.warehouse_name} />
              <StatCell label="Region" value={po.region} />
              <StatCell label="Tanggal dibuat" value={formatDate(po.created_date)} mono />
              <StatCell label="Diminta tiba" value={formatDate(po.requested_receipt_date)} mono />
              <StatCell label="Mata uang" value={po.currency} mono />
              <StatCell label="Dibuat oleh" value={po.created_by} />
            </dl>
          </Card>

          <section aria-label="Ringkasan kuantitas PO">
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
              <div className="border border-hairline bg-canvas p-4">
                <p className="font-mono text-[11px] uppercase tracking-[0.04em] text-ink-muted">Jumlah baris</p>
                <p className="font-mono tabular mt-1.5 text-xl text-ink">{formatNumber(totals.line_count)}</p>
              </div>
              <div className="border border-hairline bg-canvas p-4">
                <p className="font-mono text-[11px] uppercase tracking-[0.04em] text-ink-muted">Qty dipesan</p>
                <p className="font-mono tabular mt-1.5 text-xl text-ink">{formatNumber(totals.ordered_qty)}</p>
              </div>
              <div className="border border-hairline bg-canvas p-4">
                <p className="font-mono text-[11px] uppercase tracking-[0.04em] text-ink-muted">Qty diterima</p>
                <p className="font-mono tabular mt-1.5 text-xl text-success">{formatNumber(totals.received_qty)}</p>
              </div>
              <div className="border border-hairline bg-canvas p-4">
                <p className="font-mono text-[11px] uppercase tracking-[0.04em] text-ink-muted">Outstanding</p>
                <p className="font-mono tabular mt-1.5 text-xl text-ink">{formatNumber(totals.outstanding_qty)}</p>
              </div>
              <div className="border border-hairline bg-canvas p-4">
                <p className="font-mono text-[11px] uppercase tracking-[0.04em] text-ink-muted">Baris overdue</p>
                <p
                  className={`font-mono tabular mt-1.5 text-xl ${
                    totals.overdue_lines > 0 ? "text-critical" : "text-ink"
                  }`}
                >
                  {formatNumber(totals.overdue_lines)}
                </p>
              </div>
            </div>
          </section>

          <Card eyebrow="Rincian Item" title="Baris purchase order">
            <DataTable<Schemas["PurchaseOrderLine"]>
              caption="Baris purchase order"
              rows={data.lines}
              rowKey={(r) => r.po_line_id}
              emptyMessage="Tidak ada baris item pada purchase order ini."
              columns={[
                { key: "line_number", header: "#", align: "right", render: (r) => formatNumber(r.line_number) },
                {
                  key: "sku_id",
                  header: "SKU",
                  render: (r) => (
                    <Link
                      className="font-mono text-xs text-link hover:underline"
                      href={withFilters(`/inventory/${po.warehouse_id}/${r.sku_id}`)}
                    >
                      {r.sku_id}
                    </Link>
                  ),
                },
                { key: "sku_name", header: "Produk" },
                { key: "category", header: "Kategori", render: (r) => r.category.replace(/_/g, " ") },
                {
                  key: "promised_receipt_date",
                  header: "Janji terima",
                  render: (r) => <span className="font-mono text-xs">{formatDate(r.promised_receipt_date)}</span>,
                },
                {
                  key: "actual_receipt_date",
                  header: "Terima aktual",
                  render: (r) => <span className="font-mono text-xs">{formatDate(r.actual_receipt_date)}</span>,
                },
                {
                  key: "ordered_qty",
                  header: "Dipesan",
                  align: "right",
                  render: (r) => `${formatNumber(r.ordered_qty)} ${r.uom}`,
                },
                {
                  key: "received_qty",
                  header: "Diterima",
                  align: "right",
                  render: (r) => formatNumber(r.received_qty),
                },
                {
                  key: "outstanding_qty",
                  header: "Outstanding",
                  align: "right",
                  render: (r) => formatNumber(r.outstanding_qty),
                },
                {
                  key: "unit_cost_idr",
                  header: "Harga satuan",
                  align: "right",
                  render: (r) => formatIDR(r.unit_cost_idr),
                },
                {
                  key: "lead_time_variance_days",
                  header: "Var. lead time (h)",
                  align: "right",
                  render: (r) => formatNumber(r.lead_time_variance_days, 1),
                },
                {
                  key: "line_status",
                  header: "Status",
                  render: (r) => (
                    <span className="flex items-center gap-1.5">
                      <StateBadge status={r.line_status} />
                      {r.is_overdue && <StatusBadge tone="critical">Overdue</StatusBadge>}
                    </span>
                  ),
                },
              ]}
            />
          </Card>
        </div>
      )}
    </>
  );
}
