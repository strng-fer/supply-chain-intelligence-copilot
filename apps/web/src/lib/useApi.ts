"use client";

import { useCallback, useEffect, useState } from "react";
import { apiFetch, ApiError, type Query } from "./api";

export interface ApiState<T> {
  data: T | null;
  error: ApiError | null;
  loading: boolean;
  reload: () => void;
}

interface Result<T> {
  key: string | null;
  data: T | null;
  error: ApiError | null;
}

/**
 * Fetches `path` whenever path or query changes. Pass `null` to skip.
 * Data from a previous query is never shown while a new query loads.
 */
export function useApi<T>(path: string | null, query?: Query): ApiState<T> {
  const [nonce, setNonce] = useState(0);
  const queryKey = JSON.stringify(query ?? {});
  const reqKey = path === null ? null : `${path}|${queryKey}|${nonce}`;
  const [result, setResult] = useState<Result<T>>({ key: null, data: null, error: null });

  useEffect(() => {
    if (path === null || reqKey === null) return;
    const ctrl = new AbortController();
    apiFetch<T>(path, { query: JSON.parse(queryKey) as Query, signal: ctrl.signal })
      .then((data) => setResult({ key: reqKey, data, error: null }))
      .catch((e: unknown) => {
        if ((e as Error).name === "AbortError") return;
        const error = e instanceof ApiError ? e : new ApiError(0, "ERROR", String(e));
        setResult({ key: reqKey, data: null, error });
      });
    return () => ctrl.abort();
  }, [path, queryKey, reqKey]);

  const reload = useCallback(() => setNonce((n) => n + 1), []);
  const current = result.key === reqKey;
  return {
    data: current ? result.data : null,
    error: current ? result.error : null,
    loading: reqKey !== null && !current,
    reload,
  };
}
