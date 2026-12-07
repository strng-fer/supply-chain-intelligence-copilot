"use client";

import { MessageSquareText } from "lucide-react";
import Link from "next/link";
import { RiskBadge, StateBadge } from "@/components/ui/badges";
import { Card, ErrorState, PageHeader } from "@/components/ui/basics";
import { BreakdownBarChart, TrendChart } from "@/components/ui/charts";
import { btnPrimary, KpiGrid } from "@/components/ui/controls";
import { DataTable } from "@/components/ui/DataTable";
import { KpiCard } from "@/components/ui/KpiCard";
import type { Schemas } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useFilters } from "@/lib/filters";
import { formatDate, formatIDR, formatNumber, formatPercent } from "@/lib/format";
import { useApi } from "@/lib/useApi";

type Overview = Schemas["OverviewResponse"];
type StockoutRow = Schemas["StockoutRow"];
type DelayedRow = Schemas["DelayedRow"];

const PROMPTS = [
  "Jelaskan penyebab shipment terlambat minggu ini",
  "SKU dengan risiko stockout tertinggi dalam 7 hari",
];

export default function OverviewPage() {
  const { filters, withFilters, error: filterError } = useFilters();
  const { hasRole } = useAuth();
  const { data, error, loading, reload } = useApi<Overview>(filterError ? null : "/overview", filters);
  const k = data?.kpis;

  return (
    <>
      <PageHeader
        eyebrow="Control Tower"
        title="Overview"
        description="Ringkasan KPI operasional dan exception utama untuk filter aktif. Semua angka dihitung dari view analytics database demo."
      />
      {error && (
        <div className="mb-4">
          <ErrorState error={error} onRetry={reload} />
        </div>
      )}
      <KpiGrid>
        <KpiCard loading={loading} kpi={k?.otif} href={withFilters("/logistics")} />
        <KpiCard loading={loading} kpi={k?.fill_rate} href={withFilters("/logistics")} />
        <KpiCard loading={loading} kpi={k?.stockout_risk_count} href={withFilters("/inventory")} />
        <KpiCard loading={loading} kpi={k?.inventory_value_idr} href={withFilters("/inventory")} />
        <KpiCard loading={loading} kpi={k?.supplier_otd} href={withFilters("/procurement?tab=scorecard")} />
        <KpiCard loading={loading} kpi={k?.delayed_shipments} href={withFilters("/logistics?late_only=true")} />
      </KpiGrid>

      <div className="mt-6 grid grid-cols-1 gap-4 lg:grid-cols-2">
        <TrendChart
          eyebrow="Performa Pengiriman"
          title="Tren OTIF harian"
          rows={data?.otif_trend}
          xKey="day"
          series={[{ key: "otif_pct", label: "OTIF %", color: "#1b5162", unit: "%" }]}
          summary="OTIF per tanggal janji kirim; hari tanpa shipment due tampil kosong."
        />
        <TrendChart
          eyebrow="Risiko SLA"
          title="Tren keterlambatan"
          rows={data?.delay_trend}
          xKey="day"
          series={[
            { key: "late", label: "Shipment terlambat", color: "#d93829", unit: "count" },
            { key: "due", label: "Shipment due", color: "#5a6f77", unit: "count" },
          ]}
        />
      </div>

      <div className="mt-6 grid grid-cols-1 gap-4 lg:grid-cols-2">
        <Card
          eyebrow="Exception Prioritas"
          title="SKU berisiko stockout (7 hari)"
          actions={
            <Link className="text-xs font-medium text-link hover:underline" href={withFilters("/inventory")}>
              Lihat semua
            </Link>
          }
        >
          <DataTable<StockoutRow>
            caption="SKU dengan proyeksi stok 7 hari terburuk"
            loading={loading}
            rows={data?.top_stockout}
            rowKey={(r) => `${r.warehouse_id}-${r.sku_id}`}
            columns={[
              {
                key: "sku",
                header: "SKU",
                render: (r) => (
                  <Link className="font-medium text-link hover:underline" href={withFilters(`/inventory/${r.warehouse_id}/${r.sku_id}`)}>
                    {r.sku_name}
                  </Link>
                ),
              },
              { key: "warehouse_name", header: "Warehouse" },
              {
                key: "projected_available_7d",
                header: "Proyeksi 7h",
                align: "right",
                render: (r) => formatNumber(r.projected_available_7d),
              },
              {
                key: "safety_stock_units",
                header: "Safety stock",
                align: "right",
                render: (r) => formatNumber(r.safety_stock_units),
              },
              { key: "risk_status", header: "Status", render: (r) => <RiskBadge status={r.risk_status} /> },
            ]}
          />
        </Card>
        <Card
          eyebrow="Exception Prioritas"
          title="Shipment paling terlambat"
          actions={
            <Link
              className="text-xs font-medium text-link hover:underline"
              href={withFilters("/logistics?late_only=true")}
            >
              Lihat semua
            </Link>
          }
        >
          <DataTable<DelayedRow>
            caption="Shipment dengan keterlambatan terbesar"
            loading={loading}
            rows={data?.top_delayed}
            rowKey={(r) => r.shipment_id}
            columns={[
              {
                key: "shipment_id",
                header: "Shipment",
                render: (r) => (
                  <Link className="font-mono text-xs text-link hover:underline" href={withFilters(`/logistics/shipments/${r.shipment_id}`)}>
                    {r.shipment_id}
                  </Link>
                ),
              },
              { key: "carrier_name", header: "Carrier" },
              {
                key: "promised_delivery_date",
                header: "Janji",
                render: (r) => <span className="font-mono text-xs">{formatDate(r.promised_delivery_date)}</span>,
              },
              { key: "delay_days", header: "Telat (hari)", align: "right", render: (r) => formatNumber(r.delay_days) },
              { key: "status", header: "Status", render: (r) => <StateBadge status={r.status} /> },
            ]}
          />
        </Card>
      </div>

      <div className="mt-6 grid grid-cols-1 gap-4 lg:grid-cols-2">
        <BreakdownBarChart
          eyebrow="Perbandingan Gudang"
          title="OTIF dan delay rate per warehouse"
          rows={data?.by_warehouse}
          xKey="name"
          xLabel="Warehouse"
          series={[
            { key: "otif_pct", label: "OTIF %", color: "#1b5162", unit: "%" },
            { key: "delay_rate_pct", label: "Delay rate %", color: "#d93829", unit: "%" },
          ]}
        />
        <Card eyebrow="Portfolio Inventory" title="Komposisi kategori">
          <DataTable<Schemas["CategoryMix"]>
            caption="Nilai inventory dan SKU berisiko per kategori"
            loading={loading}
            rows={data?.category_mix}
            rowKey={(r) => r.category}
            columns={[
              { key: "category", header: "Kategori", render: (r) => r.category.replace(/_/g, " ") },
              {
                key: "inventory_value_idr",
                header: "Nilai inventory",
                align: "right",
                render: (r) => formatIDR(r.inventory_value_idr),
              },
              {
                key: "at_risk_count",
                header: "SKU-lokasi berisiko",
                align: "right",
                render: (r) => `${formatNumber(r.at_risk_count)} / ${formatNumber(r.sku_locations)}`,
              },
            ]}
          />
        </Card>
      </div>

      {hasRole("ANALYST") && (
        <Card
          className="mt-6"
          variant="dark"
          eyebrow="AI Copilot"
          title="Tanya Copilot"
          actions={
            <Link href={withFilters("/copilot")} className={btnPrimary}>
              Buka Copilot
            </Link>
          }
        >
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
            {PROMPTS.map((p) => (
              <Link
                key={p}
                href={withFilters(`/copilot?q=${encodeURIComponent(p)}`)}
                className="flex min-h-[44px] items-center gap-3 border border-navy-panel bg-navy-card px-4 py-3 text-sm text-white transition-colors hover:border-coral-soft/70 hover:bg-navy-panel"
              >
                <MessageSquareText aria-hidden className="h-4 w-4 shrink-0 text-coral-soft" />
                <span>{p}</span>
              </Link>
            ))}
          </div>
          <p className="mt-4 font-mono text-xs text-ink-pale">
            Filter aktif ikut dikirim ke Copilot. OTIF periode ini: {formatPercent(k?.otif?.value as number | null)}.
          </p>
        </Card>
      )}
    </>
  );
}
