"use client";

import clsx from "clsx";
import { AlertTriangle, Info, Inbox, RotateCw } from "lucide-react";
import { useId } from "react";
import type { ApiError } from "@/lib/api";

export function Card({ className, children, title, actions }: {
  className?: string;
  children: React.ReactNode;
  title?: React.ReactNode;
  actions?: React.ReactNode;
}) {
  return (
    <section className={clsx("min-w-0 rounded-[var(--radius-card)] border border-line bg-surface p-4", className)}>
      {(title || actions) && (
        <header className="mb-3 flex items-center justify-between gap-2">
          {title && <h2 className="text-sm font-semibold text-ink">{title}</h2>}
          {actions}
        </header>
      )}
      {children}
    </section>
  );
}

export function PageHeader({ title, description, actions }: {
  title: string;
  description?: string;
  actions?: React.ReactNode;
}) {
  return (
    <div className="mb-4 flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="text-xl font-semibold text-ink">{title}</h1>
        {description && <p className="mt-1 max-w-3xl text-sm text-muted">{description}</p>}
      </div>
      {actions}
    </div>
  );
}

export function EmptyState({ title, description }: { title: string; description?: string }) {
  return (
    <div className="flex flex-col items-center justify-center gap-2 py-10 text-center text-muted">
      <Inbox aria-hidden className="h-6 w-6" />
      <p className="font-medium text-ink">{title}</p>
      {description && <p className="max-w-md text-sm">{description}</p>}
    </div>
  );
}

export function ErrorState({ error, onRetry }: { error: ApiError | Error; onRetry?: () => void }) {
  const requestId = "requestId" in error ? error.requestId : null;
  return (
    <div role="alert" className="flex flex-col items-start gap-2 rounded-lg border border-critical/30 bg-critical/5 p-4 text-sm">
      <p className="flex items-center gap-2 font-medium text-critical">
        <AlertTriangle aria-hidden className="h-4 w-4" /> Gagal memuat data
      </p>
      <p className="text-ink">{error.message}</p>
      {requestId && <p className="text-xs text-muted">Request ID: {requestId}</p>}
      {onRetry && (
        <button type="button" onClick={onRetry} className="inline-flex items-center gap-1 rounded-md border border-line bg-surface px-2 py-1 text-xs hover:bg-bg">
          <RotateCw aria-hidden className="h-3 w-3" /> Coba lagi
        </button>
      )}
    </div>
  );
}

export function LoadingSkeleton({ rows = 3, className }: { rows?: number; className?: string }) {
  return (
    <div aria-busy="true" aria-label="Memuat data" className={clsx("space-y-2", className)}>
      {Array.from({ length: rows }).map((_, i) => (
        <div key={i} className="h-4 animate-pulse rounded bg-line" />
      ))}
    </div>
  );
}

export function InfoTip({ text, label = "Info" }: { text: string; label?: string }) {
  const id = useId();
  return (
    <span className="group relative inline-flex">
      <button type="button" aria-label={label} aria-describedby={id} className="text-muted hover:text-ink">
        <Info aria-hidden className="h-3.5 w-3.5" />
      </button>
      <span role="tooltip" id={id} className="pointer-events-none absolute left-1/2 top-5 z-30 hidden w-64 -translate-x-1/2 rounded-md bg-ink p-2 text-xs font-normal text-white shadow-lg group-focus-within:block group-hover:block">
        {text}
      </span>
    </span>
  );
}
