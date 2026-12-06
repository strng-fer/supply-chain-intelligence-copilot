"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useCallback, useMemo } from "react";

export const PAGE_SIZE = 25;

/**
 * Page, sort, order and page-specific params (e.g. status, late_only) stored in the URL
 * next to the global filters, so drilldown links and reloads keep the same view.
 */
export function useListParams<K extends string>(extraKeys: readonly K[], defaultSort: string, defaultOrder: "asc" | "desc") {
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();

  const extras = useMemo(() => {
    const out = {} as Partial<Record<K, string>>;
    for (const k of extraKeys) {
      const v = params.get(k);
      if (v) out[k] = v;
    }
    return out;
  }, [params, extraKeys]);

  const page = Math.max(1, Number(params.get("page") ?? "1") || 1);
  const sort = params.get("sort") ?? defaultSort;
  const order = (params.get("order") as "asc" | "desc" | null) ?? defaultOrder;

  const update = useCallback(
    (patch: Record<string, string | null>, resetPage = true) => {
      const next = new URLSearchParams(params.toString());
      for (const [k, v] of Object.entries(patch)) {
        if (v) next.set(k, v);
        else next.delete(k);
      }
      if (resetPage && !("page" in patch)) next.delete("page");
      const s = next.toString();
      router.replace(s ? `${pathname}?${s}` : pathname, { scroll: false });
    },
    [params, pathname, router],
  );

  return {
    extras,
    page,
    sort,
    order,
    query: { ...extras, page, page_size: PAGE_SIZE, sort, order },
    setExtra: (k: K, v: string | null) => update({ [k]: v }),
    setPage: (p: number) => update({ page: String(p) }, false),
    setSort: (s: string, o: "asc" | "desc") => update({ sort: s, order: o }),
  };
}
