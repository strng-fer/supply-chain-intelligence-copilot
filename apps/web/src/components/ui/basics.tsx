"use client";

import clsx from "clsx";
import { AlertTriangle, Info, Inbox, RotateCw } from "lucide-react";
import { useEffect, useId, useRef, useState } from "react";
import type { ApiError } from "@/lib/api";

export type CardVariant = "default" | "warm" | "dark" | "elevated";

const CARD_VARIANT: Record<CardVariant, string> = {
  default: "border border-hairline bg-canvas text-ink",
  warm: "border border-hairline bg-surface-warm text-ink",
  dark: "border border-navy-panel bg-navy-deep text-white",
  elevated: "border border-hairline bg-canvas text-ink shadow-[var(--shadow-level-1)]",
};

export function Card({
  className,
  children,
  title,
  eyebrow,
  actions,
  variant = "default",
}: {
  className?: string;
  children: React.ReactNode;
  title?: React.ReactNode;
  eyebrow?: string;
  actions?: React.ReactNode;
  variant?: CardVariant;
}) {
  const isDark = variant === "dark";
  return (
    <section
      data-surface={isDark ? "dark" : undefined}
      className={clsx("min-w-0 rounded-none p-4 sm:p-5", CARD_VARIANT[variant], className)}
    >
      {(eyebrow || title || actions) && (
        <header className="mb-3.5 flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0">
            {eyebrow && (
              <p
                className={clsx(
                  "mb-1 font-mono text-[11px] uppercase tracking-[0.06em]",
                  isDark ? "text-coral-soft" : "text-eyebrow-red",
                )}
              >
                {eyebrow}
              </p>
            )}
            {title && (
              <h2 className={clsx("text-base font-medium leading-snug", isDark ? "text-white" : "text-ink")}>
                {title}
              </h2>
            )}
          </div>
          {actions}
        </header>
      )}
      {children}
    </section>
  );
}

export function PageHeader({
  eyebrow,
  title,
  description,
  actions,
}: {
  eyebrow?: string;
  title: string;
  description?: string;
  actions?: React.ReactNode;
}) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-4 border-b border-hairline pb-4">
      <div className="min-w-0">
        {eyebrow && (
          <p className="mb-1 font-mono text-[11px] uppercase tracking-[0.06em] text-eyebrow-red">{eyebrow}</p>
        )}
        <h1 className="text-[clamp(1.5rem,2.4vw,2rem)] font-medium leading-tight tracking-[-0.01em] text-ink">
          {title}
        </h1>
        {description && <p className="mt-1.5 max-w-3xl text-sm leading-relaxed text-ink-muted">{description}</p>}
      </div>
      {actions}
    </div>
  );
}

export function EmptyState({
  title,
  description,
  action,
}: {
  title: string;
  description?: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="flex flex-col items-center justify-center gap-2 border border-dashed border-input-border/60 bg-surface-warm/70 px-6 py-10 text-center text-ink-muted">
      <Inbox aria-hidden className="h-6 w-6 text-navy-teal" />
      <p className="font-medium text-ink">{title}</p>
      {description && <p className="max-w-md text-sm leading-relaxed">{description}</p>}
      {action && <div className="mt-2">{action}</div>}
    </div>
  );
}

export function ErrorState({ error, onRetry }: { error: ApiError | Error; onRetry?: () => void }) {
  const requestId = "requestId" in error ? error.requestId : null;
  return (
    <div
      role="alert"
      className="flex flex-col items-start gap-2 rounded-none border border-[#f2b8b2] border-l-[3px] border-l-critical-btn bg-[#fdf2f0] p-4 text-sm"
    >
      <p className="flex items-center gap-2 font-medium text-critical">
        <AlertTriangle aria-hidden className="h-4 w-4 shrink-0" /> Gagal memuat data
      </p>
      <p className="text-ink">{error.message}</p>
      {requestId && <p className="font-mono text-xs text-ink-muted">Request ID: {requestId}</p>}
      {onRetry && (
        <button
          type="button"
          onClick={onRetry}
          className="inline-flex min-h-[40px] items-center gap-1.5 rounded-none border border-input-border bg-canvas px-3 py-1.5 text-xs font-medium text-ink transition-colors hover:bg-surface-warm"
        >
          <RotateCw aria-hidden className="h-3.5 w-3.5" /> Coba lagi
        </button>
      )}
    </div>
  );
}

export function LoadingSkeleton({
  rows = 3,
  className,
  label = "Memuat data...",
}: {
  rows?: number;
  className?: string;
  label?: string;
}) {
  return (
    <div aria-busy="true" aria-label={label} className={clsx("space-y-2.5", className)}>
      <p className="font-mono text-xs text-ink-muted">{label}</p>
      {Array.from({ length: rows }).map((_, i) => (
        <div key={i} className="h-3.5 bg-surface-stone" />
      ))}
    </div>
  );
}

export function InfoTip({ text, label = "Info" }: { text: string; label?: string }) {
  const id = useId();
  const [pinned, setPinned] = useState(false);
  const [hovered, setHovered] = useState(false);
  const [focused, setFocused] = useState(false);
  const rootRef = useRef<HTMLSpanElement>(null);
  const pointerDownRef = useRef(false);
  const open = pinned || hovered || focused;

  useEffect(() => {
    if (!open) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setPinned(false);
        setHovered(false);
        setFocused(false);
      }
    };
    const onPointerDown = (e: MouseEvent | TouchEvent) => {
      if (rootRef.current && !rootRef.current.contains(e.target as Node)) {
        setPinned(false);
        setHovered(false);
        setFocused(false);
      }
    };
    document.addEventListener("keydown", onKeyDown);
    document.addEventListener("mousedown", onPointerDown);
    document.addEventListener("touchstart", onPointerDown);
    return () => {
      document.removeEventListener("keydown", onKeyDown);
      document.removeEventListener("mousedown", onPointerDown);
      document.removeEventListener("touchstart", onPointerDown);
    };
  }, [open]);

  return (
    <span
      ref={rootRef}
      className="relative inline-flex"
      onMouseEnter={() => setHovered(true)}
      onMouseLeave={() => setHovered(false)}
    >
      <button
        type="button"
        aria-label={label}
        aria-expanded={open}
        aria-describedby={open ? id : undefined}
        onPointerDown={() => {
          pointerDownRef.current = true;
        }}
        onClick={(e) => {
          e.stopPropagation();
          pointerDownRef.current = false;
          if (pinned) {
            setPinned(false);
            setHovered(false);
            setFocused(false);
          } else {
            setPinned(true);
          }
        }}
        onFocus={() => {
          if (pointerDownRef.current) {
            pointerDownRef.current = false;
            return;
          }
          setFocused(true);
        }}
        onBlur={(e) => {
          if (!rootRef.current?.contains(e.relatedTarget as Node | null)) {
            setFocused(false);
          }
        }}
        className="inline-flex h-8 w-8 items-center justify-center rounded-none text-ink-muted transition-colors hover:bg-surface-warm hover:text-ink"
      >
        <Info aria-hidden className="h-3.5 w-3.5" />
      </button>
      {open && (
        <span
          role="tooltip"
          id={id}
          className="absolute right-0 top-9 z-30 w-64 max-w-[calc(100vw-2rem)] rounded-none bg-ink p-3 text-xs font-normal leading-relaxed text-white shadow-[var(--shadow-level-1)]"
        >
          {text}
        </span>
      )}
    </span>
  );
}
