"use client";

import clsx from "clsx";
import { ArrowRight } from "lucide-react";
import Link from "next/link";
import type { Kpi } from "@/lib/api";
import { formatKpi, formatNumber } from "@/lib/format";
import { InfoTip } from "./basics";

export const GLOSSARY: Record<string, string> = {
  otif: "On Time In Full: shipment yang tiba paling lambat pada tanggal janji dan dengan kuantitas lengkap.",
  supplier_otd: "Supplier On-Time Delivery: baris PO yang diterima paling lambat pada tanggal janji supplier.",
  fill_rate: "Fill rate: total kuantitas terkirim dibagi total kuantitas dipesan.",
  stockout_risk_count: "Jumlah pasangan SKU dan warehouse dengan proyeksi stok 7 hari di bawah safety stock.",
  stock_cover: "Stock cover: stok tersedia dibagi rata-rata forecast harian. N/A bila forecast nol.",
};

/** KPI tile. The definition tooltip sits outside the drilldown link so no interactive element is nested. */
export function KpiCard({ kpi, href, loading }: { kpi?: Kpi | null; href?: string; loading?: boolean }) {
  const na = !kpi || kpi.status === "na" || kpi.value === null;
  const body = (
    <div className="flex h-full flex-col justify-between">
      <div>
        <span className="block pr-8 font-mono text-[11px] uppercase tracking-[0.04em] text-ink-muted">
          {kpi?.label ?? "Memuat"}
        </span>
        {loading ? (
          <span className="mt-2.5 block">
            <span className="sr-only">Memuat nilai KPI</span>
            <span aria-hidden className="block h-7 w-24 bg-surface-stone" />
          </span>
        ) : (
          <span
            className={clsx(
              "font-mono tabular mt-2 block text-[clamp(1.3rem,1.8vw,1.6rem)] font-normal leading-tight",
              na ? "text-ink-muted" : "text-ink",
            )}
          >
            {formatKpi(kpi)}
          </span>
        )}
        {kpi && !na && kpi.denominator !== null && kpi.denominator !== undefined && kpi.unit === "%" && (
          <span className="font-mono tabular mt-1.5 block text-xs text-ink-muted">
            {formatNumber(kpi.numerator as number | null)} / {formatNumber(kpi.denominator)}
          </span>
        )}
        {kpi && !na && kpi.denominator !== null && kpi.denominator !== undefined && kpi.unit === "count" && !kpi.key.endsWith("_units") && (
          <span className="font-mono tabular mt-1.5 block text-xs text-ink-muted">
            dari {formatNumber(kpi.denominator)}
          </span>
        )}
        {kpi && na && !loading && (
          <span className="mt-1.5 block text-xs text-ink-muted">Tidak ada populasi data untuk filter ini.</span>
        )}
      </div>
      {href && (
        <span className="mt-3 inline-flex items-center gap-1 text-xs font-medium text-link">
          Lihat detail <ArrowRight aria-hidden className="h-3.5 w-3.5" />
        </span>
      )}
    </div>
  );

  const cls = "block h-full rounded-none border border-hairline bg-canvas p-4";
  return (
    <div className="relative min-w-0">
      {href ? (
        <Link
          href={href}
          className={clsx(cls, "transition-[border-color,box-shadow] hover:border-navy-teal hover:shadow-[var(--shadow-level-1)]")}
        >
          {body}
        </Link>
      ) : (
        <div className={cls}>{body}</div>
      )}
      {kpi && (
        <span className="absolute right-2.5 top-2.5">
          <InfoTip label={`Definisi ${kpi.label}`} text={GLOSSARY[kpi.key] ?? kpi.definition} />
        </span>
      )}
    </div>
  );
}
