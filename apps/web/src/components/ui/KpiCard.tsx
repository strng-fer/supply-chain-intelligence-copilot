"use client";

import Link from "next/link";
import clsx from "clsx";
import type { Kpi } from "@/lib/api";
import { formatKpi, formatNumber } from "@/lib/format";
import { InfoTip } from "./basics";

export const GLOSSARY: Record<string, string> = {
  otif: "On Time In Full: shipment yang tiba paling lambat pada tanggal janji dan dengan kuantitas lengkap.",
  supplier_otd: "Supplier On-Time Delivery: baris PO yang diterima paling lambat pada tanggal janji supplier.",
  fill_rate: "Fill rate: total kuantitas terkirim dibagi total kuantitas dipesan.",
  stockout_risk_count: "Jumlah pasangan SKU×warehouse dengan proyeksi stok 7 hari di bawah safety stock.",
  stock_cover: "Stock cover: stok tersedia dibagi rata-rata forecast harian. N/A bila forecast nol.",
};

export function KpiCard({ kpi, href, loading }: { kpi?: Kpi | null; href?: string; loading?: boolean }) {
  const na = !kpi || kpi.status === "na" || kpi.value === null;
  const body = (
    <>
      <div className="flex items-center gap-1 text-xs font-medium text-muted">
        <span>{kpi?.label ?? "…"}</span>
        {kpi && <InfoTip label={`Definisi ${kpi.label}`} text={GLOSSARY[kpi.key] ?? kpi.definition} />}
      </div>
      {loading ? (
        <div aria-busy="true" className="mt-2 h-7 w-24 animate-pulse rounded bg-line" />
      ) : (
        <p className={clsx("tabular mt-1 text-2xl font-semibold", na ? "text-muted" : "text-ink")}>{formatKpi(kpi)}</p>
      )}
      {kpi && !na && kpi.denominator !== null && kpi.denominator !== undefined && kpi.unit === "%" && (
        <p className="tabular mt-1 text-xs text-muted">
          {formatNumber(kpi.numerator as number | null)} / {formatNumber(kpi.denominator)}
        </p>
      )}
      {kpi && !na && kpi.denominator !== null && kpi.denominator !== undefined && kpi.unit === "count" && (
        <p className="tabular mt-1 text-xs text-muted">dari {formatNumber(kpi.denominator)}</p>
      )}
      {kpi && na && !loading && <p className="mt-1 text-xs text-muted">Tidak ada populasi data untuk filter ini.</p>}
    </>
  );
  const cls = "block rounded-[var(--radius-card)] border border-line bg-surface p-4";
  return href ? (
    <Link href={href} className={clsx(cls, "transition hover:border-accent/50 hover:shadow-sm")}>
      {body}
    </Link>
  ) : (
    <div className={cls}>{body}</div>
  );
}
