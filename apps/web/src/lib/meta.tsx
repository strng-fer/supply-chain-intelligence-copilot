"use client";

import { createContext, useContext } from "react";
import type { ApiError, Schemas } from "./api";
import { useApi } from "./useApi";

export type MetaResponse = Schemas["MetaResponse"];

interface MetaState {
  meta: MetaResponse | null;
  error: ApiError | null;
  loading: boolean;
}

const MetaContext = createContext<MetaState>({ meta: null, error: null, loading: true });

/** Loads /meta once (dimensions, as_of date, default filters). Mount only for signed-in users. */
export function MetaProvider({ children }: { children: React.ReactNode }) {
  const { data, error, loading } = useApi<MetaResponse>("/meta");
  return (
    <MetaContext.Provider value={{ meta: data, error, loading }}>{children}</MetaContext.Provider>
  );
}

export function useMeta(): MetaState {
  return useContext(MetaContext);
}
