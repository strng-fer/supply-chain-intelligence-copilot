"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { btnPrimary, inputCls } from "@/components/ui/controls";
import { ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";

const DEMO_ACCOUNTS = [
  ["manager", "manager-demo", "Manager: semua dashboard, Copilot, approve"],
  ["analyst", "analyst-demo", "Analyst: Copilot, report, draft rekomendasi"],
  ["viewer", "viewer-demo", "Viewer: hanya membaca dashboard"],
  ["admin", "admin-demo", "Admin: semua akses + admin"],
] as const;

const CAPABILITIES = [
  "KPI operasional terukur: OTIF, fill rate, risiko stockout 7 hari, dan supplier OTD.",
  "Drilldown langsung ke detail SKU per gudang, timeline shipment, dan purchase order.",
  "AI Copilot berbasis SQL analytics read-only dan sitasi dokumen SOP internal.",
  "Workflow persetujuan rekomendasi bersimulasi dengan jejak audit append-only.",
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
    <div className="grid min-h-screen grid-cols-1 lg:grid-cols-12">
      <section
        data-surface="dark"
        className="flex flex-col justify-between border-b border-navy-panel bg-navy-deep p-8 text-white lg:col-span-5 lg:border-b-0 lg:border-r lg:p-12"
      >
        <div>
          <p className="font-mono text-xs uppercase tracking-[0.08em] text-coral-soft">
            Synthetic Demo Environment
          </p>
          <div className="mt-4 flex items-start gap-3">
            <span aria-hidden className="mt-2 h-8 w-1.5 shrink-0 bg-primary" />
            <p className="text-[clamp(1.75rem,3vw,2.5rem)] font-medium leading-[1.15] tracking-[-0.01em] text-white">
              <span className="text-coral">Supply Chain</span> Intelligence Copilot
            </p>
          </div>
          <p className="mt-5 max-w-md text-base leading-relaxed text-ink-pale">
            Workspace analisis operasional dan dukungan keputusan berbasis bukti untuk Nusantara Distribusi Pangan
            (perusahaan dan data fiktif).
          </p>
          <ul className="mt-8 space-y-3 border-t border-navy-panel pt-6 text-sm text-ink-pale">
            {CAPABILITIES.map((item) => (
              <li key={item} className="flex items-start gap-2.5">
                <span aria-hidden className="mt-2 h-1.5 w-1.5 shrink-0 bg-mint" />
                <span>{item}</span>
              </li>
            ))}
          </ul>
        </div>
        <p className="mt-8 border-t border-navy-panel pt-4 font-mono text-[11px] uppercase tracking-[0.05em] text-ink-subtle">
          Seluruh metrik dihitung oleh view analytics deterministik.
        </p>
      </section>

      <main className="flex items-center justify-center bg-surface-warm p-6 lg:col-span-7 lg:p-12">
        <div className="w-full max-w-md border border-hairline bg-canvas p-7 shadow-[var(--shadow-level-2)] sm:p-8">
          <p className="font-mono text-[11px] uppercase tracking-[0.06em] text-eyebrow-red">Autentikasi Workspace</p>
          <h1 className="mt-1 text-2xl font-medium text-ink">Masuk ke workspace</h1>
          <p className="mt-3 border border-[#e5be67] bg-[#fef7e8] px-3 py-2 font-mono text-xs text-[#925600]">
            Aplikasi demo, semua data bersifat sintetis/fiktif.
          </p>
          <form onSubmit={submit} className="mt-6 flex flex-col gap-4">
            <label className="flex flex-col gap-1.5 font-mono text-[11px] uppercase tracking-[0.04em] text-navy-teal">
              Username
              <input
                required
                autoComplete="username"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                className={`${inputCls} w-full font-sans text-sm normal-case tracking-normal`}
                placeholder="Masukkan username"
              />
            </label>
            <label className="flex flex-col gap-1.5 font-mono text-[11px] uppercase tracking-[0.04em] text-navy-teal">
              Password
              <input
                required
                type="password"
                autoComplete="current-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className={`${inputCls} w-full font-sans text-sm normal-case tracking-normal`}
                placeholder="Masukkan password"
              />
            </label>
            {error && (
              <p role="alert" className="border border-[#f2b8b2] bg-[#fdf2f0] px-3 py-2 text-sm text-critical">
                {error}
              </p>
            )}
            <button type="submit" disabled={busy} className={`${btnPrimary} w-full`}>
              {busy ? "Masuk…" : "Masuk"}
            </button>
          </form>
          {process.env.NODE_ENV !== "production" || process.env.NEXT_PUBLIC_SHOW_DEMO_ACCOUNTS === "1" ? (
            <div className="mt-6 border-t border-hairline pt-5">
              <p className="mb-2.5 font-mono text-[11px] uppercase tracking-[0.05em] text-navy-teal">
                Akun demo (khusus development)
              </p>
              <ul className="space-y-2">
                {DEMO_ACCOUNTS.map(([u, p, d]) => (
                  <li key={u}>
                    <button
                      type="button"
                      className="flex min-h-[44px] w-full flex-col items-start justify-center border border-hairline bg-surface-warm/70 px-3 py-2 text-left transition-colors hover:border-navy-teal hover:bg-surface-warm"
                      onClick={() => {
                        setUsername(u);
                        setPassword(p);
                      }}
                    >
                      <span className="font-mono text-xs font-medium text-link">
                        {u} / {p}
                      </span>
                      <span className="text-xs text-ink-muted">{d}</span>
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          ) : null}
        </div>
      </main>
    </div>
  );
}

export default function LoginPage() {
  return (
    <Suspense>
      <LoginForm />
    </Suspense>
  );
}
