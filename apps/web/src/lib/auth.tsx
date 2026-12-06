"use client";

import { useRouter } from "next/navigation";
import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { apiFetch, getToken, TOKEN_KEY, type Schemas, type UserPublic } from "./api";

export type Role = "VIEWER" | "ANALYST" | "MANAGER" | "ADMIN";
const RANK: Record<Role, number> = { VIEWER: 0, ANALYST: 1, MANAGER: 2, ADMIN: 3 };

export function roleAtLeast(role: string | undefined, min: Role): boolean {
  if (!role || !(role in RANK)) return false;
  return RANK[role as Role] >= RANK[min];
}

interface AuthState {
  user: UserPublic | null;
  ready: boolean;
  login: (username: string, password: string) => Promise<void>;
  logout: () => void;
  hasRole: (min: Role) => boolean;
}

const AuthContext = createContext<AuthState | null>(null);
const USER_KEY = "scic.user";

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const [user, setUser] = useState<UserPublic | null>(null);
  // Without a stored token there is nothing to validate, so the session is ready immediately.
  const [ready, setReady] = useState(() => typeof window !== "undefined" && !getToken());

  useEffect(() => {
    if (!getToken()) return;
    apiFetch<{ user: UserPublic }>("/auth/me")
      .then((r) => setUser(r.user))
      .catch(() => window.sessionStorage.removeItem(TOKEN_KEY))
      .finally(() => setReady(true));
  }, []);

  const login = useCallback(async (username: string, password: string) => {
    const r = await apiFetch<Schemas["LoginResponse"]>("/auth/login", {
      method: "POST",
      body: { username, password },
    });
    window.sessionStorage.setItem(TOKEN_KEY, r.access_token);
    window.sessionStorage.setItem(USER_KEY, JSON.stringify(r.user));
    setUser(r.user);
  }, []);

  const logout = useCallback(() => {
    window.sessionStorage.removeItem(TOKEN_KEY);
    window.sessionStorage.removeItem(USER_KEY);
    setUser(null);
    router.replace("/login");
  }, [router]);

  const value = useMemo<AuthState>(
    () => ({ user, ready, login, logout, hasRole: (min) => roleAtLeast(user?.role, min) }),
    [user, ready, login, logout],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
