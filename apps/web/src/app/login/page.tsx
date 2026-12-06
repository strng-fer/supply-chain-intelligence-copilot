"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";

const DEMO_ACCOUNTS = [
  ["manager", "manager-demo", "Manager: semua dashboard, Copilot, approve"],
  ["analyst", "analyst-demo", "Analyst: Copilot, report, draft rekomendasi"],
  ["viewer", "viewer-demo", "Viewer: hanya membaca dashboard"],
  ["admin", "admin-demo", "Admin: semua akses + admin"],
];

function LoginForm() {
  const { login } = useAuth();
  const router = useRouter();
  const params = useSearchParams();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const next = params.get("next");
  const target = next && next.startsWith("/") && !next.startsWith("//") ? next : "/";

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await login(username, password);
      router.replace(target);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Login gagal.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="flex min-h-screen items-center justify-center p-4">
      <div className="w-full max-w-sm rounded-[var(--radius-card)] border border-line bg-surface p-6">
        <h1 className="text-lg font-semibold">Supply Chain Intelligence Copilot</h1>
        <p className="mt-1 text-xs text-warning">Aplikasi demo, semua data sintetis/fiktif.</p>
        <form onSubmit={submit} className="mt-5 flex flex-col gap-3">
          <label className="flex flex-col gap-1 text-sm">
            Username
            <input required autoComplete="username" value={username} onChange={(e) => setUsername(e.target.value)} className="h-9 rounded-md border border-line px-2" />
          </label>
          <label className="flex flex-col gap-1 text-sm">
            Password
            <input required type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} className="h-9 rounded-md border border-line px-2" />
          </label>
          {error && <p role="alert" className="text-sm text-critical">{error}</p>}
          <button type="submit" disabled={busy} className="h-9 rounded-md bg-accent text-sm font-medium text-white disabled:opacity-60">
            {busy ? "Masuk…" : "Masuk"}
          </button>
        </form>
        {process.env.NODE_ENV !== "production" || process.env.NEXT_PUBLIC_SHOW_DEMO_ACCOUNTS === "1" ? (
          <div className="mt-5 border-t border-line pt-4 text-xs text-muted">
            <p className="mb-2 font-medium text-ink">Akun demo (khusus development)</p>
            <ul className="space-y-1">
              {DEMO_ACCOUNTS.map(([u, p, d]) => (
                <li key={u}>
                  <button type="button" className="text-accent underline-offset-2 hover:underline" onClick={() => { setUsername(u); setPassword(p); }}>
                    {u} / {p}
                  </button>{" "}
                  · {d}
                </li>
              ))}
            </ul>
          </div>
        ) : null}
      </div>
    </main>
  );
}

export default function LoginPage() {
  return (
    <Suspense>
      <LoginForm />
    </Suspense>
  );
}
