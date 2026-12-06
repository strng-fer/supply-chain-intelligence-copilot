"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useCallback, useMemo } from "react";
import { useMeta } from "./meta";

export const FILTER_KEYS = ["date_from", "date_to", "region", "warehouse_id", "category"] as const;
export type FilterKey = (typeof FILTER_KEYS)[number];
export type Filters = Partial<Record<FilterKey, string>>;

export const MAX_SPAN_DAYS = 120;

/** Returns an Indonesian error message, or null when the filter combination is valid. */
export function validateFilters(f: Filters, maxSpan = MAX_SPAN_DAYS): string | null {
  if (f.date_from && f.date_to) {
    const from = Date.parse(f.date_from);
    const to = Date.parse(f.date_to);
    if (Number.isNaN(from) || Number.isNaN(to)) return "Format tanggal tidak valid.";
    if (from > to) return "Tanggal mulai harus sebelum atau sama dengan tanggal akhir.";
    if ((to - from) / 86_400_000 + 1 > maxSpan) return `Rentang tanggal maksimal ${maxSpan} hari.`;
  }
  return null;
}

export function pickFilters(params: URLSearchParams): Filters {
  const out: Filters = {};
  for (const k of FILTER_KEYS) {
    const v = params.get(k);
    if (v) out[k] = v;
  }
  return out;
}

export function filtersToSearch(f: Filters): string {
  const p = new URLSearchParams();
  for (const k of FILTER_KEYS) if (f[k]) p.set(k, f[k] as string);
  const s = p.toString();
  return s ? `?${s}` : "";
}

/** Appends the given filters to an href, keeping any query the href already has. */
export function hrefWithFilters(href: string, f: Filters): string {
  const [path, existing] = href.split("?");
  const p = new URLSearchParams(existing ?? "");
  for (const k of FILTER_KEYS) if (f[k] && !p.has(k)) p.set(k, f[k] as string);
  const s = p.toString();
  return s ? `${path}?${s}` : path;
}

export function useFilters() {
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const { meta } = useMeta();
  const filters = useMemo(() => pickFilters(new URLSearchParams(params.toString())), [params]);

  /** Filters with dataset defaults filled in, for display. */
  const effective: Filters = useMemo(
    () => ({
      date_from: filters.date_from ?? meta?.default_filters?.date_from,
      date_to: filters.date_to ?? meta?.default_filters?.date_to,
      region: filters.region,
      warehouse_id: filters.warehouse_id,
      category: filters.category,
    }),
    [filters, meta],
  );

  const setFilters = useCallback(
    (patch: Filters) => {
      const next = new URLSearchParams(params.toString());
      for (const [k, v] of Object.entries(patch)) {
        if (v) next.set(k, v);
        else next.delete(k);
      }
      next.delete("page");
      const s = next.toString();
      router.replace(s ? `${pathname}?${s}` : pathname, { scroll: false });
    },
    [params, pathname, router],
  );

  const resetFilters = useCallback(() => {
    const next = new URLSearchParams(params.toString());
    for (const k of FILTER_KEYS) next.delete(k);
    next.delete("page");
    const s = next.toString();
    router.replace(s ? `${pathname}?${s}` : pathname, { scroll: false });
  }, [params, pathname, router]);

  const withFilters = useCallback((href: string) => hrefWithFilters(href, filters), [filters]);

  return { filters, effective, setFilters, resetFilters, withFilters, error: validateFilters(effective) };
}
