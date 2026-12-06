"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { StateBadge, StatusBadge } from "@/components/ui/badges";
import { Card, ErrorState, LoadingSkeleton, PageHeader } from "@/components/ui/basics";
import { DataTable } from "@/components/ui/DataTable";
import type { Schemas } from "@/lib/api";
import { useFilters } from "@/lib/filters";
import { formatDate, formatIDR, formatNumber } from "@/lib/format";
import { useApi } from "@/lib/useApi";

type Detail = Schemas["PurchaseOrderDetailResponse"];

export default function PurchaseOrderDetailPage() {
  const { id } = useParams<{ id: string }>();
  const { withFilters } = useFilters();
  const { data, error, loading, reload } = useApi<Detail>(`/procurement/purchase-orders/${encodeURIComponent(id)}`);
  const h = data?.purchase_order;
  const t = data?.totals;

  return (
    <>
      <PageHeader title={`PO ${id}`} description="Header PO dan baris PO. Status header dan status baris ditampilkan terpisah." actions={<Link href={withFilters("/procurement")} className="text-sm text-accent">← Kembali ke Procurement</Link>} />
      {error && <ErrorState error={error} onRetry={reload} />}
      {loading && <LoadingSkeleton rows={6} />}
      {h && t && data && (
        <>
          <Card title="Header PO" actions={<StateBadge status={h.status} />}>
            <dl className="grid grid-cols-2 gap-4 md:grid-cols-4">
              {[
                ["Supplier (fiktif)", h.supplier_name],
                ["Warehouse tujuan", h.warehouse_name],
                ["Dibuat", formatDate(h.created_date)],
                ["Diminta tiba", formatDate(h.requested_receipt_date)],
                ["Total dipesan", formatNumber(t.ordered_qty)],
                ["Total diterima", formatNumber(t.received_qty)],
                ["Outstanding", formatNumber(t.outstanding_qty)],
                ["Baris overdue", formatNumber(t.overdue_lines)],
              ].map(([label, value]) => (
                <div key={label}>
                  <dt className="text-xs text-muted">{label}</dt>
                  <dd className="tabular text-sm font-medium">{value}</dd>
                </div>
              ))}
            </dl>
          </Card>
          <Card className="mt-4" title="Baris PO">
            <DataTable<Schemas["PurchaseOrderLine"]>
              caption="Baris purchase order"
              rows={data.lines}
              rowKey={(r) => r.po_line_id}
              columns={[
                { key: "line_number", header: "#" },
                { key: "sku_name", header: "Produk", render: (r) => `${r.sku_id} · ${r.sku_name}` },
                { key: "ordered_qty", header: "Dipesan", align: "right", render: (r) => formatNumber(r.ordered_qty) },
                { key: "received_qty", header: "Diterima", align: "right", render: (r) => formatNumber(r.received_qty) },
                { key: "outstanding_qty", header: "Outstanding", align: "right", render: (r) => formatNumber(r.outstanding_qty) },
                { key: "unit_cost_idr", header: "Biaya/unit", align: "right", render: (r) => formatIDR(r.unit_cost_idr) },
                { key: "promised_receipt_date", header: "Janji", render: (r) => formatDate(r.promised_receipt_date) },
                { key: "actual_receipt_date", header: "Diterima tgl", render: (r) => formatDate(r.actual_receipt_date) },
                { key: "lead_time_variance_days", header: "Var. (hari)", align: "right", render: (r) => formatNumber(r.lead_time_variance_days) },
                { key: "line_status", header: "Status baris", render: (r) => <span className="flex gap-1"><StateBadge status={r.line_status} />{r.is_overdue && <StatusBadge tone="critical">Overdue</StatusBadge>}</span> },
              ]}
            />
            <p className="mt-3 text-xs text-muted">Varians positif = diterima lebih lambat dari janji. Aplikasi demo tidak dapat memposting goods receipt atau mengubah PO.</p>
          </Card>
        </>
      )}
    </>
  );
}
