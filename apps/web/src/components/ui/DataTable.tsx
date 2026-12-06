"use client";

import clsx from "clsx";
import { ArrowDown, ArrowUp, ChevronLeft, ChevronRight } from "lucide-react";
import type { ApiError } from "@/lib/api";
import { formatNumber } from "@/lib/format";
import { EmptyState, ErrorState } from "./basics";

export interface Column<T> {
  key: string;
  header: string;
  render?: (row: T) => React.ReactNode;
  sortable?: boolean;
  align?: "left" | "right";
}

export interface DataTableProps<T> {
  columns: Column<T>[];
  rows: T[] | null | undefined;
  rowKey: (row: T) => string;
  total?: number;
  page?: number;
  pageSize?: number;
  sort?: string | null;
  order?: "asc" | "desc";
  onSortChange?: (sort: string, order: "asc" | "desc") => void;
  onPageChange?: (page: number) => void;
  loading?: boolean;
  error?: ApiError | null;
  onRetry?: () => void;
  emptyMessage?: string;
  caption?: string;
}

export function DataTable<T>(p: DataTableProps<T>) {
  if (p.error) return <ErrorState error={p.error} onRetry={p.onRetry} />;
  const rows = p.rows ?? [];
  const pages = p.total && p.pageSize ? Math.max(1, Math.ceil(p.total / p.pageSize)) : 1;
  const toggle = (key: string) => {
    if (!p.onSortChange) return;
    const order = p.sort === key && p.order === "asc" ? "desc" : "asc";
    p.onSortChange(key, order);
  };
  return (
    <div>
      <div className="overflow-x-auto">
        <table className="w-full min-w-[720px] border-collapse text-sm">
          {p.caption && <caption className="sr-only">{p.caption}</caption>}
          <thead>
            <tr className="border-b border-line text-left text-xs text-muted">
              {p.columns.map((c) => {
                const active = p.sort === c.key;
                return (
                  <th
                    key={c.key}
                    scope="col"
                    aria-sort={active ? (p.order === "asc" ? "ascending" : "descending") : undefined}
                    className={clsx("whitespace-nowrap px-2 py-2 font-medium", c.align === "right" && "text-right")}
                  >
                    {c.sortable && p.onSortChange ? (
                      <button type="button" onClick={() => toggle(c.key)} className="inline-flex items-center gap-1 hover:text-ink">
                        {c.header}
                        {active && (p.order === "asc" ? <ArrowUp aria-hidden className="h-3 w-3" /> : <ArrowDown aria-hidden className="h-3 w-3" />)}
                      </button>
                    ) : (
                      c.header
                    )}
                  </th>
                );
              })}
            </tr>
          </thead>
          <tbody>
            {p.loading
              ? Array.from({ length: 5 }).map((_, i) => (
                  <tr key={`s${i}`} className="border-b border-line">
                    <td colSpan={p.columns.length} className="px-2 py-3">
                      <div aria-busy="true" className="h-4 animate-pulse rounded bg-line" />
                    </td>
                  </tr>
                ))
              : rows.map((r) => (
                  <tr key={p.rowKey(r)} className="border-b border-line last:border-0 hover:bg-bg">
                    {p.columns.map((c) => (
                      <td key={c.key} className={clsx("whitespace-nowrap px-2 py-2", c.align === "right" && "tabular text-right")}>
                        {c.render ? c.render(r) : String((r as Record<string, unknown>)[c.key] ?? "—")}
                      </td>
                    ))}
                  </tr>
                ))}
          </tbody>
        </table>
      </div>
      {!p.loading && rows.length === 0 && <EmptyState title={p.emptyMessage ?? "Tidak ada data untuk filter ini."} />}
      {p.onPageChange && p.total !== undefined && p.total > 0 && (
        <nav aria-label="Paginasi" className="mt-3 flex items-center justify-between text-xs text-muted">
          <span>
            Halaman {p.page} dari {pages} · {formatNumber(p.total)} baris
          </span>
          <span className="flex gap-1">
            <button type="button" aria-label="Halaman sebelumnya" disabled={(p.page ?? 1) <= 1} onClick={() => p.onPageChange?.((p.page ?? 1) - 1)} className="rounded border border-line p-1 disabled:opacity-40">
              <ChevronLeft aria-hidden className="h-4 w-4" />
            </button>
            <button type="button" aria-label="Halaman berikutnya" disabled={(p.page ?? 1) >= pages} onClick={() => p.onPageChange?.((p.page ?? 1) + 1)} className="rounded border border-line p-1 disabled:opacity-40">
              <ChevronRight aria-hidden className="h-4 w-4" />
            </button>
          </span>
        </nav>
      )}
    </div>
  );
}
