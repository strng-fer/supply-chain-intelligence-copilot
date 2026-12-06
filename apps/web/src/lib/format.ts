import type { Kpi } from "./api";

const LOCALE = "id-ID";
export const NA = "N/A";

const isMissing = (v: unknown): v is null | undefined =>
  v === null || v === undefined || (typeof v === "number" && Number.isNaN(v));

export function formatNumber(v: number | null | undefined, digits = 0): string {
  if (isMissing(v)) return NA;
  return new Intl.NumberFormat(LOCALE, {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  }).format(v);
}

export function formatIDR(v: number | null | undefined): string {
  if (isMissing(v)) return NA;
  return `Rp ${formatNumber(Math.round(v))}`;
}

export function formatPercent(v: number | null | undefined, digits = 1): string {
  if (isMissing(v)) return NA;
  return `${formatNumber(v, digits)}%`;
}

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"];

/** "2026-12-06" or ISO timestamp → "06 Des 2026". Date-only strings are not shifted by timezone. */
export function formatDate(v: string | null | undefined): string {
  if (!v) return NA;
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(v);
  if (!m) return v;
  return `${m[3]} ${MONTHS[Number(m[2]) - 1]} ${m[1]}`;
}

export function formatDateTime(v: string | null | undefined): string {
  if (!v) return NA;
  const d = new Date(v);
  if (Number.isNaN(d.getTime())) return v;
  const time = new Intl.DateTimeFormat(LOCALE, {
    hour: "2-digit",
    minute: "2-digit",
    timeZone: "Asia/Jakarta",
  }).format(d);
  return `${formatDate(v)} ${time} WIB`;
}

export function formatValue(v: number | null | undefined, unit: string | null | undefined): string {
  if (isMissing(v)) return NA;
  switch (unit) {
    case "%":
      return formatPercent(v);
    case "IDR":
      return formatIDR(v);
    case "days":
      return `${formatNumber(v, 1)} hari`;
    default:
      return formatNumber(v);
  }
}

export function formatKpi(kpi: Pick<Kpi, "value" | "unit" | "status"> | null | undefined): string {
  if (!kpi || kpi.status === "na") return NA;
  return formatValue(kpi.value as number | null, kpi.unit);
}
