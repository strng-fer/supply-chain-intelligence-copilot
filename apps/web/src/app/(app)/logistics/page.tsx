"use client";

import Link from "next/link";
import { LateBadge, StateBadge, StatusBadge } from "@/components/ui/badges";
import { Card, ErrorState, PageHeader } from "@/components/ui/basics";
import { BreakdownBarChart, TrendChart } from "@/components/ui/charts";
import { CheckboxField, KpiGrid, SelectField } from "@/components/ui/controls";
import { DataTable } from "@/components/ui/DataTable";
import { KpiCard } from "@/components/ui/KpiCard";
import type { Schemas } from "@/lib/api";
import { useFilters } from "@/lib/filters";
import { formatDate, formatNumber } from "@/lib/format";
import { useMeta } from "@/lib/meta";
import { useApi } from "@/lib/useApi";
import { useListParams } from "@/lib/useListParams";

type Summary = Schemas["LogisticsSummaryResponse"];
type ShipPage = Schemas["ShipmentPage"];
type Row = Schemas["ShipmentRow"];
const EXTRA = ["status", "carrier", "late_only"] as const;
const STATUSES = ["PENDING", "IN_TRANSIT", "DELIVERED", "DELAYED", "CANCELLED"];

export default function LogisticsPage() {
  const { filters, withFilters, error: filterError } = useFilters();
  const { meta } = useMeta();
  const list = useListParams(EXTRA, "promised_delivery_date", "desc");
  const summary = useApi<Summary>(filterError ? null : "/logistics/summary", filters);
  const ships = useApi<ShipPage>(filterError ? null : "/logistics/shipments", { ...filters, ...list.query });
  const k = summary.data?.kpis;
  const c = summary.data?.charts;

  return (
    <>
      <PageHeader
        eyebrow="Logistics & Delivery"
        title="Logistics"
        description="Status shipment, ketepatan waktu, dan pola keterlambatan per carrier, warehouse asal, dan wilayah tujuan. Pola adalah asosiasi, bukan penyebab terbukti."
      />
      {summary.error && (
        <div className="mb-4">
          <ErrorState error={summary.error} onRetry={summary.reload} />
        </div>
      )}
      <KpiGrid>
        <KpiCard loading={summary.loading} kpi={k?.due_shipments} />
        <KpiCard loading={summary.loading} kpi={k?.delivered_shipments} />
        <KpiCard loading={summary.loading} kpi={k?.in_transit_shipments} />
        <KpiCard
          loading={summary.loading}
          kpi={k?.delayed_shipments}
          href={withFilters("/logistics?late_only=true")}
        />
        <KpiCard loading={summary.loading} kpi={k?.otif} />
        <KpiCard loading={summary.loading} kpi={k?.delay_rate} />
      </KpiGrid>

      <div className="mt-6 grid grid-cols-1 gap-4 lg:grid-cols-2">
        <BreakdownBarChart
          eyebrow="Distribusi Status"
          title="Shipment per status"
          rows={c?.by_status}
          xKey="status"
          xLabel="Status"
          series={[{ key: "count", label: "Jumlah", color: "#1b5162" }]}
        />
        <TrendChart
          eyebrow="Tren SLA"
          title="Tren on-time"
          rows={c?.on_time_trend}
          xKey="day"
          series={[
            { key: "otif_pct", label: "OTIF %", color: "#1b5162", unit: "%" },
            { key: "delay_rate_pct", label: "Delay rate %", color: "#d93829", unit: "%" },
          ]}
        />
        <BreakdownBarChart
          eyebrow="Performa Carrier"
          title="Lead time & delay rate per carrier"
          rows={c?.lead_time_by_carrier}
          xKey="carrier_name"
          xLabel="Carrier"
          series={[
            { key: "avg_lead_time_days", label: "Rata-rata lead time (hari)", color: "#5a6f77", unit: "days" },
            { key: "delay_rate_pct", label: "Delay rate %", color: "#d93829", unit: "%" },
          ]}
        />
        <BreakdownBarChart
          eyebrow="Origin Warehouse"
          title="Delay rate per warehouse asal"
          rows={c?.delay_by_origin_warehouse}
          xKey="warehouse_name"
          xLabel="Warehouse"
          series={[{ key: "delay_rate_pct", label: "Delay rate %", color: "#d93829", unit: "%" }]}
        />
        <div className="lg:col-span-2">
          <BreakdownBarChart
            eyebrow="Koridor Tujuan"
            title="Delay rate per wilayah tujuan"
            rows={c?.delay_by_destination_region}
            xKey="destination_region"
            xLabel="Wilayah"
            series={[{ key: "delay_rate_pct", label: "Delay rate %", color: "#b76e00", unit: "%" }]}
          />
        </div>
      </div>

      <Card className="mt-6" eyebrow="Operasional Pengiriman" title="Daftar shipment">
        <div className="mb-4 flex flex-wrap items-end gap-3">
          <SelectField
            label="Status"
            value={list.extras.status}
            onChange={(v) => list.setExtra("status", v)}
            options={STATUSES.map((s) => ({ value: s, label: s.replace("_", " ") }))}
          />
          <SelectField
            label="Carrier"
            value={list.extras.carrier}
            onChange={(v) => list.setExtra("carrier", v)}
            options={(meta?.carriers ?? []).map((x) => ({ value: x, label: x }))}
          />
          <CheckboxField
            label="Hanya terlambat"
            checked={list.extras.late_only === "true"}
            onChange={(v) => list.setExtra("late_only", v ? "true" : null)}
          />
        </div>
        <DataTable<Row>
          caption="Tabel shipment"
          loading={ships.loading}
          error={ships.error}
          onRetry={ships.reload}
          rows={ships.data?.items}
          rowKey={(r) => r.shipment_id}
          total={ships.data?.total}
          page={list.page}
          pageSize={ships.data?.page_size}
          sort={list.sort}
          order={list.order}
          onSortChange={list.setSort}
          onPageChange={list.setPage}
          columns={[
            {
              key: "shipment_id",
              header: "Shipment",
              sortable: true,
              render: (r) => (
                <Link
                  className="font-mono text-xs text-link hover:underline"
                  href={withFilters(`/logistics/shipments/${r.shipment_id}`)}
                >
                  {r.shipment_id}
                </Link>
              ),
            },
            {
              key: "sales_order_id",
              header: "Sales order",
              render: (r) => <span className="font-mono text-xs">{r.sales_order_id}</span>,
            },
            { key: "warehouse_id", header: "Asal", sortable: true, render: (r) => r.warehouse_name },
            {
              key: "destination_region",
              header: "Tujuan",
              sortable: true,
              render: (r) => `${r.destination_city}, ${r.destination_region}`,
            },
            { key: "carrier_name", header: "Carrier", sortable: true },
            {
              key: "promised_delivery_date",
              header: "Janji",
              sortable: true,
              render: (r) => <span className="font-mono text-xs">{formatDate(r.promised_delivery_date)}</span>,
            },
            {
              key: "actual_delivery_date",
              header: "Aktual",
              sortable: true,
              render: (r) => <span className="font-mono text-xs">{formatDate(r.actual_delivery_date)}</span>,
            },
            {
              key: "delay_days",
              header: "Telat (hari)",
              align: "right",
              sortable: true,
              render: (r) => formatNumber(r.delay_days),
            },
            {
              key: "ordered_qty",
              header: "Qty pesan",
              align: "right",
              sortable: true,
              render: (r) => formatNumber(r.ordered_qty),
            },
            {
              key: "delivered_qty",
              header: "Qty terkirim",
              align: "right",
              sortable: true,
              render: (r) => formatNumber(r.delivered_qty),
            },
            {
              key: "status",
              header: "Status",
              sortable: true,
              render: (r) => (
                <span className="flex items-center gap-1.5">
                  <StateBadge status={r.status} />
                  {r.is_due && <LateBadge late={r.is_late} />}
                  {r.has_scan_gap && <StatusBadge tone="warning">Scan gap</StatusBadge>}
                </span>
              ),
            },
          ]}
        />
      </Card>
    </>
  );
}
