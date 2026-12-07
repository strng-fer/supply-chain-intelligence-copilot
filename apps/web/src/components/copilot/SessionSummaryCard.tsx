"use client";

import { Check, Copy, Download, FileText, Loader2, RefreshCw, X } from "lucide-react";
import { useState } from "react";
import { StatusBadge, type Tone } from "@/components/ui/badges";
import { ErrorState } from "@/components/ui/basics";
import { btnOutline } from "@/components/ui/controls";
import type { ApiError, Schemas } from "@/lib/api";
import { formatDateTime } from "@/lib/format";

type Summary = Schemas["SessionExecutiveSummary"];

const PRIORITY_BADGE: Record<string, [Tone, string]> = {
  high: ["critical", "Prioritas Tinggi"],
  medium: ["warning", "Prioritas Sedang"],
  low: ["neutral", "Prioritas Rendah"],
};

const SUMMARY_STATUS: Record<string, [Tone, string]> = {
  completed: ["ok", "Ringkasan AI"],
  partial: ["warning", "Ringkasan Parsial"],
  ai_unavailable: ["warning", "Ringkasan Otomatis"],
};

function toMarkdown(s: Summary): string {
  const lines: string[] = [
    `# ${s.title}`,
    "",
    `Dibuat: ${s.generated_at} (${s.turn_count ?? 0} giliran analisis)`,
    "",
    "## Ringkasan Eksekutif",
    s.executive_summary,
    "",
  ];
  if (s.key_findings?.length) {
    lines.push("## Temuan Kunci");
    s.key_findings.forEach((f) => lines.push(`- ${f}`));
    lines.push("");
  }
  if (s.risks_and_issues?.length) {
    lines.push("## Risiko & Isu Utama");
    s.risks_and_issues.forEach((r) => lines.push(`- ${r}`));
    lines.push("");
  }
  if (s.action_items?.length) {
    lines.push("## Rencana Tindak Lanjut");
    s.action_items.forEach((a) => lines.push(`- [${(a.priority ?? "medium").toUpperCase()}] ${a.text}`));
    lines.push("");
  }
  if (s.open_questions?.length) {
    lines.push("## Hal yang Perlu Dicek Lanjut");
    s.open_questions.forEach((q) => lines.push(`- ${q}`));
    lines.push("");
  }
  return lines.join("\n");
}

export function SessionSummaryCard({
  summary,
  loading,
  error,
  onRegenerate,
  onClose,
}: {
  summary: Summary | null;
  loading: boolean;
  error: ApiError | Error | null;
  onRegenerate: () => void;
  onClose?: () => void;
}) {
  const [copied, setCopied] = useState(false);

  if (loading) {
    return (
      <section
        aria-busy="true"
        className="border border-navy-panel bg-navy-deep p-4 text-white"
        data-surface="dark"
      >
        <p className="flex items-center gap-2 text-sm font-medium">
          <Loader2 aria-hidden className="h-4 w-4 animate-spin text-coral-soft" />
          Agent sedang merangkum seluruh sesi percakapan...
        </p>
        <p className="mt-1 font-mono text-xs text-ink-pale">
          Menggabungkan pertanyaan, fakta data terverifikasi, sitasi SOP, dan rekomendasi lintas giliran.
        </p>
      </section>
    );
  }

  if (error) {
    return <ErrorState error={error} onRetry={onRegenerate} />;
  }

  if (!summary) return null;

  const [tone, statusLabel] = SUMMARY_STATUS[summary.status ?? "completed"] ?? ["neutral", "Ringkasan"];

  async function copySummary() {
    try {
      await navigator.clipboard.writeText(toMarkdown(summary!));
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      /* clipboard permission unavailable */
    }
  }

  function downloadMarkdown() {
    const md = toMarkdown(summary!);
    const blob = new Blob([md], { type: "text/markdown;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `copilot-summary-${summary!.generated_at.slice(0, 10)}.md`;
    a.click();
    URL.revokeObjectURL(url);
  }

  return (
    <section
      aria-label="Ringkasan Sesi"
      className="border border-navy-teal/40 bg-canvas p-4 shadow-[var(--shadow-level-1)] sm:p-5"
    >
      <header className="flex flex-wrap items-start justify-between gap-3 border-b border-hairline pb-3">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <span className="inline-flex items-center gap-1.5 font-mono text-[11px] uppercase tracking-[0.06em] text-eyebrow-red">
              <FileText aria-hidden className="h-3.5 w-3.5" /> Ringkasan Sesi
            </span>
            <StatusBadge tone={tone}>{statusLabel}</StatusBadge>
            <span className="font-mono text-[11px] text-ink-muted">
              {summary.turn_count ?? 0} giliran · {formatDateTime(summary.generated_at)}
            </span>
          </div>
          <h2 className="mt-1.5 text-base font-medium text-ink">{summary.title}</h2>
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          <button
            type="button"
            onClick={onRegenerate}
            className={`${btnOutline} min-h-[36px] px-3 py-1.5 text-xs sm:min-h-[34px]`}
          >
            <RefreshCw aria-hidden className="h-3.5 w-3.5" /> Perbarui
          </button>
          <button
            type="button"
            onClick={() => void copySummary()}
            className={`${btnOutline} min-h-[36px] px-3 py-1.5 text-xs sm:min-h-[34px]`}
          >
            {copied ? <Check aria-hidden className="h-3.5 w-3.5 text-success" /> : <Copy aria-hidden className="h-3.5 w-3.5" />}
            {copied ? "Tersalin" : "Salin"}
          </button>
          <button
            type="button"
            onClick={downloadMarkdown}
            className={`${btnOutline} min-h-[36px] px-3 py-1.5 text-xs sm:min-h-[34px]`}
          >
            <Download aria-hidden className="h-3.5 w-3.5" /> .md
          </button>
          {onClose && (
            <button
              type="button"
              onClick={onClose}
              aria-label="Tutup panel ringkasan"
              className="inline-flex min-h-[36px] min-w-[36px] items-center justify-center border border-input-border bg-canvas text-ink-muted hover:bg-surface-warm hover:text-ink sm:min-h-[34px] sm:min-w-[34px]"
            >
              <X aria-hidden className="h-4 w-4" />
            </button>
          )}
        </div>
      </header>

      {summary.note && (
        <p className="mt-3 border border-[#e5be67] bg-[#fef7e8] px-3 py-2 text-xs text-ink">{summary.note}</p>
      )}

      <div className="mt-3 space-y-4 text-sm leading-relaxed text-ink">
        <div>
          <p className="whitespace-pre-wrap">{summary.executive_summary}</p>
        </div>

        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          {!!summary.key_findings?.length && (
            <div className="border border-hairline bg-surface-warm/70 p-3">
              <h3 className="mb-2 font-mono text-[11px] font-medium uppercase tracking-[0.06em] text-navy-teal">
                Temuan Kunci
              </h3>
              <ul className="list-disc space-y-1.5 pl-4 text-xs leading-relaxed text-ink">
                {summary.key_findings.map((item, i) => (
                  <li key={i}>{item}</li>
                ))}
              </ul>
            </div>
          )}

          {!!summary.risks_and_issues?.length && (
            <div className="border border-hairline bg-surface-warm/70 p-3">
              <h3 className="mb-2 font-mono text-[11px] font-medium uppercase tracking-[0.06em] text-navy-teal">
                Risiko & Isu Utama
              </h3>
              <ul className="list-disc space-y-1.5 pl-4 text-xs leading-relaxed text-ink">
                {summary.risks_and_issues.map((item, i) => (
                  <li key={i}>{item}</li>
                ))}
              </ul>
            </div>
          )}
        </div>

        {!!summary.action_items?.length && (
          <div className="border border-hairline bg-canvas p-3">
            <h3 className="mb-2 font-mono text-[11px] font-medium uppercase tracking-[0.06em] text-navy-teal">
              Rencana Tindak Lanjut
            </h3>
            <ul className="space-y-2">
              {summary.action_items.map((item, i) => {
                const [ptone, plabel] = PRIORITY_BADGE[item.priority ?? "medium"] ?? ["neutral", "Sedang"];
                return (
                  <li key={i} className="flex flex-wrap items-start justify-between gap-2 text-xs text-ink">
                    <span className="flex-1 leading-relaxed">{item.text}</span>
                    <StatusBadge tone={ptone}>{plabel}</StatusBadge>
                  </li>
                );
              })}
            </ul>
          </div>
        )}

        {!!summary.open_questions?.length && (
          <div className="border-t border-hairline pt-3">
            <h3 className="mb-1.5 font-mono text-[11px] font-medium uppercase tracking-[0.06em] text-ink-muted">
              Perlu Ditindaklanjuti
            </h3>
            <ul className="list-disc space-y-1 pl-4 text-xs text-ink-muted">
              {summary.open_questions.map((q, i) => (
                <li key={i}>{q}</li>
              ))}
            </ul>
          </div>
        )}
      </div>

      {(summary.provider || summary.model) && (
        <p className="mt-3 border-t border-hairline pt-2 font-mono text-[11px] text-ink-muted">
          Disusun oleh {summary.provider || "sistem"}
          {summary.model ? ` · ${summary.model}` : ""}
        </p>
      )}
    </section>
  );
}
