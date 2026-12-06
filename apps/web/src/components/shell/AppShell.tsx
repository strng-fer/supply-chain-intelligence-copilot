"use client";

import { Database, LogOut, Menu, X } from "lucide-react";
import { usePathname, useRouter } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { useAuth } from "@/lib/auth";
import { formatDate } from "@/lib/format";
import { MetaProvider, useMeta } from "@/lib/meta";
import { GlobalFilterBar } from "./GlobalFilterBar";
import { SidebarNav } from "./SidebarNav";

export function SyntheticDataLabel() {
  const { meta } = useMeta();
  return (
    <span title={meta?.disclaimer ?? "Semua data adalah data demo sintetis."} className="inline-flex items-center gap-1 rounded-full border border-warning/40 bg-warning/10 px-2 py-0.5 text-xs font-medium text-warning">
      <Database aria-hidden className="h-3 w-3" /> Data demo sintetis
    </span>
  );
}

export function FreshnessLabel() {
  const { meta } = useMeta();
  return <span className="text-xs text-muted">Data per {formatDate(meta?.as_of_date)}</span>;
}

function Topbar({ onMenu }: { onMenu: () => void }) {
  const { user, logout } = useAuth();
  return (
    <header className="sticky top-0 z-20 border-b border-line bg-surface/95 px-4 py-3 backdrop-blur">
      <div className="flex flex-wrap items-center gap-3">
        <button type="button" onClick={onMenu} className="rounded-md border border-line p-1.5 xl:hidden" aria-label="Buka navigasi">
          <Menu aria-hidden className="h-4 w-4" />
        </button>
        <div className="flex items-center gap-2">
          <SyntheticDataLabel />
          <FreshnessLabel />
        </div>
        <div className="ml-auto flex items-center gap-2 text-sm">
          <span className="hidden text-right sm:block">
            <span className="block font-medium">{user?.display_name}</span>
            <span className="block text-xs text-muted">{user?.role}</span>
          </span>
          <button type="button" onClick={logout} className="inline-flex items-center gap-1 rounded-md border border-line px-2 py-1 text-xs hover:bg-bg">
            <LogOut aria-hidden className="h-3.5 w-3.5" /> Keluar
          </button>
        </div>
      </div>
      <div className="mt-3">
        <GlobalFilterBar />
      </div>
    </header>
  );
}

function Shell({ children }: { children: React.ReactNode }) {
  const [open, setOpen] = useState(false);
  return (
    <div className="min-h-screen xl:pl-60">
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-60 border-r border-line bg-surface xl:block">
        <div className="border-b border-line px-4 py-4">
          <p className="text-sm font-semibold">Supply Chain Intelligence Copilot</p>
          <p className="text-xs text-muted">Nusantara Distribusi Pangan (fiktif)</p>
        </div>
        <SidebarNav />
      </aside>
      {open && (
        <div className="fixed inset-0 z-40 xl:hidden" role="dialog" aria-modal="true" aria-label="Navigasi">
          <button type="button" className="absolute inset-0 bg-ink/30" aria-label="Tutup navigasi" onClick={() => setOpen(false)} />
          <aside className="absolute inset-y-0 left-0 w-64 bg-surface shadow-xl">
            <div className="flex items-center justify-between border-b border-line px-4 py-3">
              <p className="text-sm font-semibold">SC Copilot</p>
              <button type="button" onClick={() => setOpen(false)} aria-label="Tutup navigasi"><X aria-hidden className="h-4 w-4" /></button>
            </div>
            <SidebarNav onNavigate={() => setOpen(false)} />
          </aside>
        </div>
      )}
      <Topbar onMenu={() => setOpen(true)} />
      <main className="mx-auto max-w-[1600px] p-4">{children}</main>
    </div>
  );
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const { user, ready } = useAuth();
  const router = useRouter();
  const pathname = usePathname();
  useEffect(() => {
    if (ready && !user) router.replace(`/login?next=${encodeURIComponent(pathname)}`);
  }, [ready, user, router, pathname]);
  if (!ready || !user) return <p className="p-6 text-sm text-muted">Memuat sesi…</p>;
  return (
    <MetaProvider>
      <Suspense fallback={<p className="p-6 text-sm text-muted">Memuat…</p>}>
        <Shell>{children}</Shell>
      </Suspense>
    </MetaProvider>
  );
}
