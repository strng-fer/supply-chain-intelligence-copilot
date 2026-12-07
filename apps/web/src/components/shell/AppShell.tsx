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
    <span
      title={meta?.disclaimer ?? "Semua data adalah data demo sintetis."}
      className="inline-flex items-center gap-1.5 rounded-[11px] border border-[#e5be67] bg-[#fef7e8] px-2.5 py-1 font-mono text-[11px] font-medium text-[#925600]"
    >
      <Database aria-hidden className="h-3 w-3 shrink-0" /> Data demo sintetis
    </span>
  );
}

export function FreshnessLabel() {
  const { meta } = useMeta();
  return <span className="font-mono text-xs text-ink-muted">Data per {formatDate(meta?.as_of_date)}</span>;
}

function BrandHeader() {
  return (
    <div className="border-b border-navy-panel px-5 py-5">
      <div className="flex items-start gap-2.5">
        <span aria-hidden className="mt-1 h-4 w-1 shrink-0 bg-primary" />
        <div>
          <p className="text-base font-medium leading-snug text-white">Supply Chain Intelligence Copilot</p>
          <p className="mt-1 font-mono text-[10px] uppercase tracking-[0.06em] text-ink-subtle">
            Nusantara Distribusi Pangan (fiktif)
          </p>
        </div>
      </div>
    </div>
  );
}

function SidebarFooter() {
  const { user } = useAuth();
  if (!user) return null;
  return (
    <div className="mt-auto border-t border-navy-panel px-5 py-4">
      <p className="truncate text-sm font-medium text-white">{user.display_name}</p>
      <div className="mt-1.5 flex items-center gap-2">
        <span className="inline-block border border-navy-panel bg-navy-card px-2 py-0.5 font-mono text-[10px] uppercase tracking-[0.06em] text-ink-pale">
          {user.role}
        </span>
      </div>
    </div>
  );
}

function Topbar({ onMenu }: { onMenu: () => void }) {
  const { user, logout } = useAuth();
  return (
    <header className="sticky top-0 z-20 border-b border-hairline bg-canvas px-4 py-2.5 lg:px-6">
      <div className="mx-auto flex max-w-[1440px] flex-wrap items-center gap-3">
        <button
          type="button"
          onClick={onMenu}
          className="inline-flex min-h-[44px] items-center gap-2 rounded-none border border-input-border bg-canvas px-3 text-sm font-medium text-ink transition-colors hover:bg-surface-warm xl:hidden"
          aria-label="Buka navigasi"
        >
          <Menu aria-hidden className="h-4 w-4" />
          <span>Menu</span>
        </button>
        <div className="flex flex-wrap items-center gap-2.5">
          <SyntheticDataLabel />
          <FreshnessLabel />
        </div>
        <div className="ml-auto flex items-center gap-3 text-sm">
          <span className="hidden text-right sm:block">
            <span className="block font-medium text-ink">{user?.display_name}</span>
            <span className="block font-mono text-[11px] uppercase tracking-[0.04em] text-ink-muted">{user?.role}</span>
          </span>
          <button
            type="button"
            onClick={logout}
            className="inline-flex min-h-[44px] items-center gap-1.5 rounded-none border border-input-border bg-canvas px-3 text-xs font-medium text-ink transition-colors hover:bg-surface-warm sm:min-h-[36px]"
          >
            <LogOut aria-hidden className="h-3.5 w-3.5" /> Keluar
          </button>
        </div>
      </div>
    </header>
  );
}

function Shell({ children }: { children: React.ReactNode }) {
  const [open, setOpen] = useState(false);

  useEffect(() => {
    if (!open) return;
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    window.addEventListener("keydown", onKeyDown);
    return () => {
      document.body.style.overflow = prevOverflow;
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [open]);

  return (
    <div className="min-h-screen bg-surface-warm xl:pl-64">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:bg-navy-deep focus:px-4 focus:py-2.5 focus:text-sm focus:font-medium focus:text-white"
      >
        Langsung ke konten utama
      </a>
      <aside
        data-surface="dark"
        className="fixed inset-y-0 left-0 z-30 hidden w-64 flex-col border-r border-navy-panel bg-navy-deep text-white xl:flex"
      >
        <BrandHeader />
        <div className="flex-1 overflow-y-auto py-2">
          <SidebarNav />
        </div>
        <SidebarFooter />
      </aside>
      {open && (
        <div className="fixed inset-0 z-40 xl:hidden" role="dialog" aria-modal="true" aria-label="Navigasi">
          <button
            type="button"
            className="absolute inset-0 bg-navy-deep/60"
            aria-label="Tutup navigasi"
            onClick={() => setOpen(false)}
          />
          <aside
            data-surface="dark"
            className="absolute inset-y-0 left-0 flex w-72 max-w-[85vw] flex-col border-r border-navy-panel bg-navy-deep text-white shadow-2xl"
          >
            <div className="flex items-center justify-between border-b border-navy-panel px-4 py-3">
              <div className="flex items-center gap-2">
                <span aria-hidden className="h-4 w-1 bg-primary" />
                <p className="text-sm font-medium text-white">SC Copilot</p>
              </div>
              <button
                type="button"
                onClick={() => setOpen(false)}
                aria-label="Tutup navigasi"
                className="inline-flex min-h-[44px] min-w-[44px] items-center justify-center rounded-none border border-navy-panel text-white transition-colors hover:bg-navy-card"
              >
                <X aria-hidden className="h-4 w-4" />
              </button>
            </div>
            <div className="flex-1 overflow-y-auto py-2">
              <SidebarNav onNavigate={() => setOpen(false)} />
            </div>
            <SidebarFooter />
          </aside>
        </div>
      )}
      <Topbar onMenu={() => setOpen(true)} />
      <div className="border-b border-hairline bg-surface-stone/80 px-4 py-3 lg:px-6">
        <div className="mx-auto max-w-[1440px]">
          <GlobalFilterBar />
        </div>
      </div>
      <main id="main-content" className="mx-auto max-w-[1440px] px-4 py-6 lg:px-6 lg:py-8">
        {children}
      </main>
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
  if (!ready || !user) return <p className="p-6 font-mono text-sm text-ink-muted">Memuat sesi…</p>;
  return (
    <MetaProvider>
      <Suspense fallback={<p className="p-6 font-mono text-sm text-ink-muted">Memuat…</p>}>
        <Shell>{children}</Shell>
      </Suspense>
    </MetaProvider>
  );
}
