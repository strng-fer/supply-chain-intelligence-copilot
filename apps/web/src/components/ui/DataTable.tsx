"use client";

import clsx from "clsx";
import { ArrowDown, ArrowUp, ArrowUpDown, ChevronLeft, ChevronRight } from "lucide-react";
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
      <div className="overflow-x-auto border border-hairline bg-canvas">
        <table className="w-full min-w-[720px] border-collapse text-sm">
          {p.caption && <caption className="sr-only">{p.caption}</caption>}
          <thead>
            <tr className="border-b border-hairline bg-surface-warm text-left font-mono text-[11px] uppercase tracking-[0.04em] text-navy-teal">
              {p.columns.map((c) => {
                const active = p.sort === c.key;
                return (
                  <th
                    key={c.key}
                    scope="col"
                    aria-sort={active ? (p.order === "asc" ? "ascending" : "descending") : undefined}
                    className={clsx("whitespace-nowrap px-3 py-2.5 font-medium", c.align === "right" && "text-right")}
                  >
                    {c.sortable && p.onSortChange ? (
                      <button
                        type="button"
                        onClick={() => toggle(c.key)}
                        className="inline-flex items-center gap-1 uppercase hover:text-ink"
                      >
                        {c.header}
                        {active ? (
                          p.order === "asc" ? (
                            <ArrowUp aria-hidden className="h-3 w-3" />
                          ) : (
                            <ArrowDown aria-hidden className="h-3 w-3" />
                          )
                        ) : (
                          <ArrowUpDown aria-hidden className="h-3 w-3 opacity-50" />
                        )}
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
            {p.loading ? (
              <>
                <tr className="border-b border-hairline">
                  <td colSpan={p.columns.length} className="px-3 py-2 font-mono text-xs text-ink-muted">
                    Memuat data tabel...
                  </td>
                </tr>
                {Array.from({ length: 4 }).map((_, i) => (
                  <tr key={`s${i}`} className="border-b border-hairline last:border-0">
                    <td colSpan={p.columns.length} className="px-3 py-3">
                      <div aria-hidden className="h-3.5 bg-surface-stone" />
                    </td>
                  </tr>
                ))}
              </>
            ) : (
              rows.map((r) => (
                <tr key={p.rowKey(r)} className="border-b border-hairline transition-colors last:border-0 hover:bg-surface-warm/70">
                  {p.columns.map((c) => (
                    <td
                      key={c.key}
                      className={clsx(
                        "whitespace-nowrap px-3 py-2.5",
                        c.align === "right" && "font-mono tabular text-right",
                      )}
                    >
                      {c.render ? c.render(r) : String((r as Record<string, unknown>)[c.key] ?? "-")}
                    </td>
                  ))}
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
      {!p.loading && rows.length === 0 && (
        <div className="mt-2">
          <EmptyState title={p.emptyMessage ?? "Tidak ada data untuk filter ini."} />
        </div>
      )}
      {p.onPageChange && p.total !== undefined && p.total > 0 && (
        <nav aria-label="Paginasi" className="mt-3 flex flex-wrap items-center justify-between gap-2 font-mono text-xs text-ink-muted">
          <span className="flex items-center gap-2">
            <span>
              Halaman <span className="inline-block bg-ink px-2 py-0.5 text-white">{p.page}</span> dari {pages} ·{" "}
              {formatNumber(p.total)} baris
            </span>
          </span>
          <span className="flex gap-1.5">
            <button
              type="button"
              aria-label="Halaman sebelumnya"
              disabled={(p.page ?? 1) <= 1}
              onClick={() => p.onPageChange?.((p.page ?? 1) - 1)}
              className="inline-flex h-10 min-w-[40px] items-center justify-center rounded-none border border-input-border bg-canvas px-2.5 text-ink transition-colors hover:bg-surface-warm disabled:cursor-not-allowed disabled:opacity-40 sm:h-9 sm:min-w-[36px]"
            >
              <ChevronLeft aria-hidden className="h-4 w-4" />
            </button>
            <button
              type="button"
              aria-label="Halaman berikutnya"
              disabled={(p.page ?? 1) >= pages}
              onClick={() => p.onPageChange?.((p.page ?? 1) + 1)}
              className="inline-flex h-10 min-w-[40px] items-center justify-center rounded-none border border-input-border bg-canvas px-2.5 text-ink transition-colors hover:bg-surface-warm disabled:cursor-not-allowed disabled:opacity-40 sm:h-9 sm:min-w-[36px]"
            >
              <ChevronRight aria-hidden className="h-4 w-4" />
            </button>
          </span>
        </nav>
      )}
    </div>
  );
}
