"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { AlertTriangle } from "lucide-react";
import { LateBadge, StateBadge } from "@/components/ui/badges";
import { Card, ErrorState, LoadingSkeleton, PageHeader } from "@/components/ui/basics";
import { DataTable } from "@/components/ui/DataTable";
import type { Schemas } from "@/lib/api";
import { useFilters } from "@/lib/filters";
import { formatDate, formatDateTime, formatNumber } from "@/lib/format";
import { useApi } from "@/lib/useApi";

type Detail = Schemas["ShipmentDetailResponse"];

function Field({ label, value }: { label: string; value: React.ReactNode }) {
  return (
    <div>
      <dt className="text-xs text-muted">{label}</dt>
      <dd className="text-sm font-medium">{value ?? "—"}</dd>
    </div>
  );
}

function ShipmentTimeline({ events }: { events: Schemas["ShipmentEvent"][] }) {
  if (events.length === 0) return <p className="text-sm text-muted">Tidak ada event tercatat.</p>;
  return (
    <ol className="relative ml-2 border-l border-line">
      {events.map((e) => (
        <li key={e.event_id} className="mb-4 ml-4">
          <span aria-hidden className={`absolute -left-1.5 mt-1 h-3 w-3 rounded-full border-2 border-surface ${e.event_type === "DELIVERY_EXCEPTION" ? "bg-critical" : e.event_type === "DELIVERED" ? "bg-success" : "bg-accent"}`} />
          <p className="text-sm font-medium">{e.event_type.replace(/_/g, " ")}</p>
          <p className="text-xs text-muted">{formatDateTime(e.event_timestamp)} · {e.event_location}</p>
          {e.event_note && <p className="mt-1 text-sm">{e.event_note}</p>}
        </li>
      ))}
    </ol>
  );
}

export default function ShipmentDetailPage() {
  const { id } = useParams<{ id: string }>();
  const { withFilters } = useFilters();
  const { data, error, loading, reload } = useApi<Detail>(`/logistics/shipments/${encodeURIComponent(id)}`);
  const s = data?.shipment;
  const o = data?.order_reference;

  return (
    <>
      <PageHeader title={`Shipment ${id}`} actions={<Link href={withFilters("/logistics")} className="text-sm text-accent">← Kembali ke Logistics</Link>} />
      {error && <ErrorState error={error} onRetry={reload} />}
      {loading && <LoadingSkeleton rows={6} />}
      {s && data && (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
          <div className="space-y-4 lg:col-span-2">
            <Card title="Ringkasan" actions={<span className="flex gap-1"><StateBadge status={s.status} />{s.is_due && <LateBadge late={s.is_late} />}</span>}>
              <dl className="grid grid-cols-2 gap-4 md:grid-cols-4">
                <Field label="Warehouse asal" value={s.warehouse_name} />
                <Field label="Tujuan" value={`${s.destination_city}, ${s.destination_region}`} />
                <Field label="Carrier" value={`${s.carrier_name} (${s.transport_mode})`} />
                <Field label="Dispatch" value={formatDate(s.dispatch_date)} />
                <Field label="Janji kirim" value={formatDate(s.promised_delivery_date)} />
                <Field label="Aktual" value={formatDate(s.actual_delivery_date)} />
                <Field label="Telat (hari)" value={formatNumber(s.delay_days)} />
                <Field label="Kode exception (sintetis)" value={s.delay_reason_code} />
              </dl>
              {s.delay_reason_code && <p className="mt-3 text-xs text-muted">Kode exception adalah kategori sintetis dan bukan bukti akar masalah.</p>}
            </Card>
            {data.scan_gap?.has_scan_gap && (
              <div role="note" className="flex gap-2 rounded-lg border border-warning/40 bg-warning/10 p-3 text-sm">
                <AlertTriangle aria-hidden className="mt-0.5 h-4 w-4 text-warning" />
                <div>
                  <p className="font-medium">Data gap teramati: event {(data.scan_gap.missing_events ?? []).join(", ")} tidak tercatat.</p>
                  <p className="text-xs text-muted">Ini adalah celah data yang teramati, bukan penyebab keterlambatan yang terbukti ({data.scan_gap.note}).</p>
                </div>
              </div>
            )}
            <Card title="Baris shipment">
              <DataTable<Schemas["ShipmentLine"]>
                caption="Baris shipment"
                rows={data.lines}
                rowKey={(r) => r.shipment_line_id}
                columns={[
                  { key: "sku_id", header: "SKU" },
                  { key: "sku_name", header: "Produk" },
                  { key: "ordered_qty", header: "Dipesan", align: "right", render: (r) => formatNumber(r.ordered_qty) },
                  { key: "shipped_qty", header: "Dikirim", align: "right", render: (r) => formatNumber(r.shipped_qty) },
                  { key: "delivered_qty", header: "Diterima", align: "right", render: (r) => formatNumber(r.delivered_qty) },
                  { key: "short_qty", header: "Kurang", align: "right", render: (r) => formatNumber(r.short_qty) },
                ]}
              />
            </Card>
          </div>
          <div className="space-y-4">
            <Card title="Timeline event">
              <ShipmentTimeline events={data.events} />
            </Card>
            {o && (
              <Card title="Referensi order">
                <dl className="grid grid-cols-2 gap-3">
                  <Field label="Sales order" value={o.sales_order_id} />
                  <Field label="Status order" value={o.order_status} />
                  <Field label="Customer (fiktif)" value={o.customer_name} />
                  <Field label="Tipe" value={o.customer_type} />
                  <Field label="Tanggal order" value={formatDate(o.order_date)} />
                  <Field label="Diminta tiba" value={formatDate(o.requested_delivery_date)} />
                </dl>
              </Card>
            )}
          </div>
        </div>
      )}
    </>
  );
}
