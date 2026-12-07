import clsx from "clsx";
import { AlertOctagon, AlertTriangle, CheckCircle2, CircleDashed, Clock } from "lucide-react";

export type Tone = "ok" | "warning" | "critical" | "neutral" | "info";

const TONE: Record<Tone, string> = {
  ok: "border-[#9ed6c4] bg-[#ebf7f3] text-[#006644]",
  warning: "border-[#e5be67] bg-[#fef7e8] text-[#925600]",
  critical: "border-[#f2b8b2] bg-[#fdf2f0] text-[#b42318]",
  neutral: "border-[#cfd6d9] bg-surface-stone text-ink-muted-strong",
  info: "border-[#bdd4ea] bg-surface-ice text-[#015aa3]",
};

const ICON: Record<Tone, typeof CheckCircle2> = {
  ok: CheckCircle2,
  warning: AlertTriangle,
  critical: AlertOctagon,
  neutral: CircleDashed,
  info: Clock,
};

export function StatusBadge({
  tone,
  children,
  className,
}: {
  tone: Tone;
  children: React.ReactNode;
  className?: string;
}) {
  const Icon = ICON[tone];
  return (
    <span
      className={clsx(
        "inline-flex items-center gap-1 whitespace-nowrap rounded-[11px] border px-2.5 py-0.5 font-mono text-[11px] font-medium",
        TONE[tone],
        className,
      )}
    >
      <Icon aria-hidden className="h-3 w-3 shrink-0" />
      {children}
    </span>
  );
}

const RISK: Record<string, [Tone, string]> = {
  OK: ["ok", "Aman"],
  AT_RISK: ["warning", "Berisiko"],
  CRITICAL: ["critical", "Kritis"],
};

export function RiskBadge({ status }: { status: string | null | undefined }) {
  const [tone, label] = RISK[status ?? ""] ?? ["neutral", status ?? "N/A"];
  return <StatusBadge tone={tone}>{label}</StatusBadge>;
}

const BAND: Record<string, [Tone, string]> = {
  GOOD: ["ok", "Baik"],
  WATCH: ["warning", "Pantau"],
  POOR: ["critical", "Buruk"],
  NA: ["neutral", "N/A"],
};

export function ScoreBadge({ band }: { band: string | null | undefined }) {
  const [tone, label] = BAND[band ?? "NA"] ?? ["neutral", band ?? "N/A"];
  return <StatusBadge tone={tone}>{label}</StatusBadge>;
}

const SHIPMENT: Record<string, Tone> = {
  DELIVERED: "ok",
  IN_TRANSIT: "info",
  PENDING: "neutral",
  DELAYED: "critical",
  CANCELLED: "neutral",
  RECEIVED: "ok",
  PARTIALLY_RECEIVED: "warning",
  PARTIAL: "warning",
  OVERDUE: "critical",
  OPEN: "neutral",
  APPROVED: "ok",
  DRAFT: "neutral",
  PENDING_REVIEW: "info",
  REJECTED: "critical",
};

export function StateBadge({ status }: { status: string | null | undefined }) {
  if (!status) return <StatusBadge tone="neutral">N/A</StatusBadge>;
  return <StatusBadge tone={SHIPMENT[status] ?? "neutral"}>{status.replace(/_/g, " ")}</StatusBadge>;
}

export function LateBadge({ late }: { late: boolean | null | undefined }) {
  if (late) return <StatusBadge tone="critical">Terlambat</StatusBadge>;
  return <StatusBadge tone="ok">Tepat waktu</StatusBadge>;
}
