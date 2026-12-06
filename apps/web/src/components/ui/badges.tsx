import clsx from "clsx";
import { AlertOctagon, AlertTriangle, CheckCircle2, CircleDashed, Clock } from "lucide-react";

export type Tone = "ok" | "warning" | "critical" | "neutral" | "info";

const TONE: Record<Tone, string> = {
  ok: "border-success/30 bg-success/10 text-success",
  warning: "border-warning/30 bg-warning/10 text-warning",
  critical: "border-critical/30 bg-critical/10 text-critical",
  neutral: "border-line bg-bg text-neutral",
  info: "border-accent/30 bg-accent/10 text-accent",
};

const ICON: Record<Tone, typeof CheckCircle2> = {
  ok: CheckCircle2,
  warning: AlertTriangle,
  critical: AlertOctagon,
  neutral: CircleDashed,
  info: Clock,
};

export function StatusBadge({ tone, children, className }: { tone: Tone; children: React.ReactNode; className?: string }) {
  const Icon = ICON[tone];
  return (
    <span className={clsx("inline-flex items-center gap-1 whitespace-nowrap rounded-full border px-2 py-0.5 text-xs font-medium", TONE[tone], className)}>
      <Icon aria-hidden className="h-3 w-3" />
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
