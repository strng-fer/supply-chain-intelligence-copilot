"use client";

import { RotateCcw, X } from "lucide-react";
import { useFilters, type Filters } from "@/lib/filters";
import { useMeta } from "@/lib/meta";

const field = "h-8 rounded-md border border-line bg-surface px-2 text-sm text-ink";

export function GlobalFilterBar() {
  const { filters, effective, setFilters, resetFilters, error } = useFilters();
  const { meta } = useMeta();
  const warehouses = (meta?.warehouses ?? []).filter((w) => !filters.region || w.region === filters.region);
  const set = (patch: Filters) => setFilters(patch);
  const chips = (Object.entries(filters) as [keyof Filters, string][]).filter(([, v]) => v);

  return (
    <div className="flex flex-col gap-2">
      <form className="flex flex-wrap items-end gap-2" aria-label="Filter global" onSubmit={(e) => e.preventDefault()}>
        <label className="flex flex-col text-xs text-muted">
          Dari
          <input type="date" className={field} value={effective.date_from ?? ""} max={meta?.as_of_date ?? undefined} onChange={(e) => set({ date_from: e.target.value })} />
        </label>
        <label className="flex flex-col text-xs text-muted">
          Sampai
          <input type="date" className={field} value={effective.date_to ?? ""} onChange={(e) => set({ date_to: e.target.value })} />
        </label>
        <label className="flex flex-col text-xs text-muted">
          Region
          <select className={field} value={filters.region ?? ""} onChange={(e) => set({ region: e.target.value, warehouse_id: "" })}>
            <option value="">Semua region</option>
            {(meta?.regions ?? []).map((r) => (
              <option key={r} value={r}>{r}</option>
            ))}
          </select>
        </label>
        <label className="flex flex-col text-xs text-muted">
          Warehouse
          <select className={field} value={filters.warehouse_id ?? ""} onChange={(e) => set({ warehouse_id: e.target.value })}>
            <option value="">Semua warehouse</option>
            {warehouses.map((w) => (
              <option key={w.id} value={w.id}>{w.name}</option>
            ))}
          </select>
        </label>
        <label className="flex flex-col text-xs text-muted">
          Kategori
          <select className={field} value={filters.category ?? ""} onChange={(e) => set({ category: e.target.value })}>
            <option value="">Semua kategori</option>
            {(meta?.categories ?? []).map((c) => (
              <option key={c} value={c}>{c.replace(/_/g, " ")}</option>
            ))}
          </select>
        </label>
        <button type="button" onClick={resetFilters} className="inline-flex h-8 items-center gap-1 rounded-md border border-line bg-surface px-2 text-sm hover:bg-bg">
          <RotateCcw aria-hidden className="h-3.5 w-3.5" /> Reset filter
        </button>
      </form>
      {error && <p role="alert" className="text-xs text-critical">{error}</p>}
      {chips.length > 0 && (
        <ul className="flex flex-wrap gap-1" aria-label="Filter aktif">
          {chips.map(([k, v]) => (
            <li key={k}>
              <button type="button" onClick={() => set({ [k]: "" })} className="inline-flex items-center gap-1 rounded-full bg-accent/10 px-2 py-0.5 text-xs text-accent" aria-label={`Hapus filter ${k} ${v}`}>
                {k}: {v} <X aria-hidden className="h-3 w-3" />
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
