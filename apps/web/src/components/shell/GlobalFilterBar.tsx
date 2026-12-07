"use client";

import { RotateCcw, X } from "lucide-react";
import { useFilters, type Filters } from "@/lib/filters";
import { useMeta } from "@/lib/meta";

const fieldCls =
  "h-11 w-full rounded-none border border-input-border bg-canvas px-3 text-sm text-ink focus:border-link sm:h-10 xl:w-auto xl:min-w-[148px]";
const labelCls = "flex flex-col font-mono text-[11px] uppercase tracking-[0.04em] text-navy-teal gap-1";

export function GlobalFilterBar() {
  const { filters, effective, setFilters, resetFilters, error } = useFilters();
  const { meta } = useMeta();
  const warehouses = (meta?.warehouses ?? []).filter((w) => !filters.region || w.region === filters.region);
  const set = (patch: Filters) => setFilters(patch);
  const chips = (Object.entries(filters) as [keyof Filters, string][]).filter(([, v]) => v);

  return (
    <div className="flex flex-col gap-2.5">
      <form
        className="grid grid-cols-2 gap-2.5 sm:grid-cols-3 xl:flex xl:flex-wrap xl:items-end xl:gap-3"
        aria-label="Filter global"
        onSubmit={(e) => e.preventDefault()}
      >
        <label className={labelCls}>
          Dari
          <input
            type="date"
            className={fieldCls}
            value={effective.date_from ?? ""}
            max={meta?.as_of_date ?? undefined}
            onChange={(e) => set({ date_from: e.target.value })}
          />
        </label>
        <label className={labelCls}>
          Sampai
          <input
            type="date"
            className={fieldCls}
            value={effective.date_to ?? ""}
            onChange={(e) => set({ date_to: e.target.value })}
          />
        </label>
        <label className={labelCls}>
          Region
          <select
            className={fieldCls}
            value={filters.region ?? ""}
            onChange={(e) => set({ region: e.target.value, warehouse_id: "" })}
          >
            <option value="">Semua region</option>
            {(meta?.regions ?? []).map((r) => (
              <option key={r} value={r}>
                {r}
              </option>
            ))}
          </select>
        </label>
        <label className={labelCls}>
          Warehouse
          <select
            className={fieldCls}
            value={filters.warehouse_id ?? ""}
            onChange={(e) => set({ warehouse_id: e.target.value })}
          >
            <option value="">Semua warehouse</option>
            {warehouses.map((w) => (
              <option key={w.id} value={w.id}>
                {w.name}
              </option>
            ))}
          </select>
        </label>
        <label className={labelCls}>
          Kategori
          <select
            className={fieldCls}
            value={filters.category ?? ""}
            onChange={(e) => set({ category: e.target.value })}
          >
            <option value="">Semua kategori</option>
            {(meta?.categories ?? []).map((c) => (
              <option key={c} value={c}>
                {c.replace(/_/g, " ")}
              </option>
            ))}
          </select>
        </label>
        <div className="flex items-end">
          <button
            type="button"
            onClick={resetFilters}
            className="inline-flex h-11 w-full items-center justify-center gap-1.5 rounded-none border border-input-border bg-canvas px-3 text-sm font-medium text-ink transition-colors hover:bg-surface-warm sm:h-10 xl:w-auto"
          >
            <RotateCcw aria-hidden className="h-3.5 w-3.5" /> Reset filter
          </button>
        </div>
      </form>
      {error && (
        <p role="alert" className="font-mono text-xs text-critical">
          {error}
        </p>
      )}
      {chips.length > 0 && (
        <ul className="flex flex-wrap gap-2" aria-label="Filter aktif">
          {chips.map(([k, v]) => (
            <li key={k}>
              <button
                type="button"
                onClick={() => set({ [k]: "" })}
                className="inline-flex min-h-[36px] items-center gap-1.5 rounded-[11px] border border-[#bdd4ea] bg-surface-ice px-3 py-1 font-mono text-xs text-[#015aa3] transition-colors hover:border-link"
                aria-label={`Hapus filter ${k} ${v}`}
              >
                {k}: {v} <X aria-hidden className="h-3 w-3" />
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
