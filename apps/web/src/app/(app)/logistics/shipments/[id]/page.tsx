"use client";

import { AlertTriangle, ArrowLeft } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { LateBadge, StateBadge } from "@/components/ui/badges";
import { Card, ErrorState, LoadingSkeleton, PageHeader } from "@/components/ui/basics";
import { btnOutline } from "@/components/ui/controls";
import { DataTable } from "@/components/ui/DataTable";
import type { Schemas } from "@/lib/api";
import { useFilters } from "@/lib/filters";
import { formatDate, formatDateTime, formatNumber } from "@/lib/format";
import { useApi } from "@/lib/useApi";

type Detail = Schemas["ShipmentDetailResponse"];

function Field({ label, value, mono = false }: { label: string; value: React.ReactNode; mono?: boolean }) {
  return (
    <div className="border border-hairline bg-surface-warm/70 p-3">
      <dt className="font-mono text-[11px] uppercase tracking-[0.04em] text-ink-muted">{label}</dt>
      <dd className={`mt-1 text-sm font-medium text-ink ${mono ? "font-mono tabular" : ""}`}>{value ?? "-"}</dd>
    </div>
  );
}

function ShipmentTimeline({ events }: { events: Schemas["ShipmentEvent"][] }) {
  if (events.length === 0) return <p className="text-sm text-ink-muted">Tidak ada event tercatat.</p>;
  return (
    <ol className="relative ml-2 border-l border-hairline">
      {events.map((e) => (
        <li key={e.event_id} className="mb-4 ml-4 last:mb-0">
          <span
            aria-hidden
            className={`absolute -left-[5px] mt-1.5 h-2.5 w-2.5 rounded-none border border-canvas ${
              e.event_type === "DELIVERY_EXCEPTION"
                ? "bg-critical-btn"
                : e.event_type === "DELIVERED"
                  ? "bg-success-btn"
                  : "bg-navy-teal"
            }`}
          />
          <p className="text-sm font-medium text-ink">{e.event_type.replace(/_/g, " ")}</p>
          <p className="font-mono text-xs text-ink-muted">
            {formatDateTime(e.event_timestamp)} · {e.event_location}
          </p>
          {e.event_note && <p className="mt-1 text-sm text-ink">{e.event_note}</p>}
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
      <PageHeader
        eyebrow="Detail Shipment"
        title={`Shipment ${id}`}
        description="Status pengiriman, baris produk, timeline tracking event, dan referensi sales order."
        actions={
          <Link href={withFilters("/logistics")} className={btnOutline}>
            <ArrowLeft aria-hidden className="h-4 w-4" /> Kembali ke Logistics
          </Link>
        }
      />
      {error && <ErrorState error={error} onRetry={reload} />}
      {loading && (
        <Card>
          <LoadingSkeleton rows={6} label="Memuat detail shipment..." />
        </Card>
      )}
      {s && data && (
        <div className="grid grid-cols-1 gap-5 lg:grid-cols-3">
          <div className="space-y-5 lg:col-span-2">
            <Card
              eyebrow="Header Shipment"
              title="Ringkasan"
              actions={
                <span className="flex flex-wrap gap-1.5">
                  <StateBadge status={s.status} />
                  {s.is_due && <LateBadge late={s.is_late} />}
                </span>
              }
            >
              <dl className="grid grid-cols-1 gap-3 sm:grid-cols-2 md:grid-cols-4">
                <Field label="Warehouse asal" value={s.warehouse_name} />
                <Field label="Tujuan" value={`${s.destination_city}, ${s.destination_region}`} />
                <Field label="Carrier" value={`${s.carrier_name} (${s.transport_mode})`} />
                <Field label="Dispatch" value={formatDate(s.dispatch_date)} mono />
                <Field label="Janji kirim" value={formatDate(s.promised_delivery_date)} mono />
                <Field label="Aktual" value={formatDate(s.actual_delivery_date)} mono />
                <Field label="Telat (hari)" value={formatNumber(s.delay_days)} mono />
                <Field label="Kode exception (sintetis)" value={s.delay_reason_code || "-"} mono />
              </dl>
              {s.delay_reason_code && (
                <p className="mt-3 text-xs text-ink-muted">
                  Kode exception adalah kategori sintetis dan bukan bukti akar masalah.
                </p>
              )}
            </Card>
            {data.scan_gap?.has_scan_gap && (
              <div
                role="note"
                className="flex gap-2.5 rounded-none border border-[#e5be67] border-l-[3px] border-l-[#925600] bg-[#fef7e8] p-3.5 text-sm"
              >
                <AlertTriangle aria-hidden className="mt-0.5 h-4 w-4 shrink-0 text-warning" />
                <div>
                  <p className="font-medium text-ink">
                    Data gap teramati: event {(data.scan_gap.missing_events ?? []).join(", ")} tidak tercatat.
                  </p>
                  <p className="mt-0.5 text-xs text-ink-muted">
                    Ini adalah celah data yang teramati, bukan penyebab keterlambatan yang terbukti ({data.scan_gap.note}).
                  </p>
                </div>
              </div>
            )}
            <Card eyebrow="Rincian Item" title="Baris shipment">
              <DataTable<Schemas["ShipmentLine"]>
                caption="Baris shipment"
                rows={data.lines}
                rowKey={(r) => r.shipment_line_id}
                columns={[
                  {
                    key: "sku_id",
                    header: "SKU",
                    render: (r) => <span className="font-mono text-xs">{r.sku_id}</span>,
                  },
                  { key: "sku_name", header: "Produk" },
                  { key: "ordered_qty", header: "Dipesan", align: "right", render: (r) => formatNumber(r.ordered_qty) },
                  { key: "shipped_qty", header: "Dikirim", align: "right", render: (r) => formatNumber(r.shipped_qty) },
                  {
                    key: "delivered_qty",
                    header: "Diterima",
                    align: "right",
                    render: (r) => formatNumber(r.delivered_qty),
                  },
                  { key: "short_qty", header: "Kurang", align: "right", render: (r) => formatNumber(r.short_qty) },
                ]}
              />
            </Card>
          </div>
          <div className="space-y-5">
            <Card eyebrow="Jejak Pergerakan" title="Timeline event">
              <ShipmentTimeline events={data.events} />
            </Card>
            {o && (
              <Card eyebrow="Sales Order" title="Referensi order">
                <dl className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <Field label="Sales order" value={o.sales_order_id} mono />
                  <Field label="Status order" value={o.order_status} mono />
                  <Field label="Customer (fiktif)" value={o.customer_name} />
                  <Field label="Tipe" value={o.customer_type} />
                  <Field label="Tanggal order" value={formatDate(o.order_date)} mono />
                  <Field label="Diminta tiba" value={formatDate(o.requested_delivery_date)} mono />
                </dl>
              </Card>
            )}
          </div>
        </div>
      )}
    </>
  );
}
