"use client";

import { AlertTriangle, Check, Copy, FilePlus2 } from "lucide-react";
import { useState } from "react";
import { StatusBadge, type Tone } from "@/components/ui/badges";
import type { Schemas } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatDate } from "@/lib/format";
import { EvidencePanel } from "./EvidencePanel";
import { RecommendationDraftForm } from "./RecommendationDraftForm";

type Answer = Schemas["CopilotAnswer"];

const STATUS: Record<string, [Tone, string]> = {
  completed: ["ok", "Selesai"],
  partial: ["warning", "Sebagian"],
  abstained: ["neutral", "Bukti tidak cukup"],
  rejected: ["critical", "Query ditolak"],
  ai_unavailable: ["warning", "Model AI tidak tersedia"],
};
const CONFIDENCE: Record<string, string> = { low: "rendah", medium: "sedang", high: "tinggi" };

function Refs({ ids }: { ids: string[] | null | undefined }) {
  if (!ids?.length) return null;
  return (
    <span className="ml-1.5 inline-flex flex-wrap gap-1">
      {ids.map((id) => (
        <a
          key={id}
          href={`#ev-${id}`}
          className="border border-[#bdd4ea] bg-surface-ice px-1.5 py-0.5 font-mono text-[11px] text-[#015aa3] transition-colors hover:border-link"
        >
          [{id}]
        </a>
      ))}
    </span>
  );
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="mt-4">
      <h3 className="mb-1.5 font-mono text-[11px] font-medium uppercase tracking-[0.06em] text-navy-teal">
        {title}
      </h3>
      <div className="text-sm leading-relaxed text-ink">{children}</div>
    </section>
  );
}

function answerToPlainText(answer: Answer): string {
  const parts: string[] = [answer.summary];
  if (answer.facts?.length) {
    parts.push("", "Temuan dari data:");
    answer.facts.forEach((f) => parts.push(`- ${f.text}`));
  }
  if (answer.sop_references?.length) {
    parts.push("", "Referensi SOP:");
    answer.sop_references.forEach((s) => parts.push(`- ${s.text}`));
  }
  if (answer.hypotheses?.length) {
    parts.push("", "Kemungkinan penyebab:");
    answer.hypotheses.forEach((h) => parts.push(`- ${h.text}`));
  }
  if (answer.recommendations?.length) {
    parts.push("", "Rekomendasi:");
    answer.recommendations.forEach((r) => parts.push(`- ${r.text}`));
  }
  return parts.join("\n");
}

export function AnswerView({ answer, devMode }: { answer: Answer; devMode: boolean }) {
  const { hasRole } = useAuth();
  const [draftFor, setDraftFor] = useState<number | null>(null);
  const [copied, setCopied] = useState(false);
  const [tone, label] = STATUS[answer.status] ?? ["neutral", answer.status];
  const f = (answer.filters_applied ?? {}) as Record<string, string | null>;
  const scope = [`${formatDate(f.date_from)} - ${formatDate(f.date_to)}`, f.region, f.warehouse_id, f.category]
    .filter(Boolean)
    .join(" · ");
  const hasEvidence =
    (answer.evidence?.analytics?.length ?? 0) > 0 || (answer.evidence?.documents?.length ?? 0) > 0;

  async function copyReply() {
    try {
      await navigator.clipboard.writeText(answerToPlainText(answer));
      setCopied(true);
      setTimeout(() => setCopied(false), 1600);
    } catch {
      /* clipboard permission unavailable */
    }
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-hairline pb-2.5">
        <div className="flex flex-wrap items-center gap-2">
          <StatusBadge tone={tone}>{label}</StatusBadge>
          <span className="font-mono text-[11px] text-ink-muted">
            Intent: {answer.intent} · Filter: {scope}
          </span>
        </div>
        <button
          type="button"
          onClick={() => void copyReply()}
          className="inline-flex min-h-[30px] items-center gap-1 border border-hairline bg-surface-warm px-2 py-1 font-mono text-[11px] text-ink-muted transition-colors hover:border-input-border hover:text-ink"
        >
          {copied ? <Check aria-hidden className="h-3 w-3 text-success" /> : <Copy aria-hidden className="h-3 w-3" />}
          {copied ? "Tersalin" : "Salin"}
        </button>
      </div>

      {answer.status === "ai_unavailable" && (
        <p
          role="note"
          className="flex gap-2 border border-[#e5be67] border-l-[3px] border-l-[#925600] bg-[#fef7e8] p-3 text-xs text-ink"
        >
          <AlertTriangle aria-hidden className="h-4 w-4 shrink-0 text-warning" /> Model AI tidak tersedia. Ringkasan
          disusun otomatis dari data; dashboard tetap berfungsi normal.
        </p>
      )}

      <section>
        <h3 className="sr-only">Ringkasan</h3>
        <p className="whitespace-pre-wrap text-sm leading-relaxed text-ink">{answer.summary}</p>
      </section>

      {!!answer.facts?.length && (
        <Section title="Temuan dari data">
          <ul className="list-disc space-y-1.5 pl-5">
            {answer.facts.map((x, i) => (
              <li key={i}>
                {x.text}
                <Refs ids={x.evidence_ids} />
              </li>
            ))}
          </ul>
        </Section>
      )}

      {!!answer.sop_references?.length && (
        <Section title="Referensi SOP">
          <ul className="list-disc space-y-1.5 pl-5">
            {answer.sop_references.map((x, i) => (
              <li key={i}>
                {x.text}
                <Refs ids={x.citation_ids} />
              </li>
            ))}
          </ul>
        </Section>
      )}

      {!!answer.hypotheses?.length && (
        <Section title="Kemungkinan penyebab (hipotesis)">
          <ul className="list-disc space-y-1.5 pl-5">
            {answer.hypotheses.map((x, i) => (
              <li key={i}>
                {x.text}{" "}
                <span className="font-mono text-xs text-ink-muted">
                  (keyakinan {CONFIDENCE[x.confidence ?? ""] ?? x.confidence ?? "N/A"})
                </span>
                <Refs ids={x.evidence_ids} />
              </li>
            ))}
          </ul>
          <p className="mt-1.5 text-xs text-ink-muted">
            Hipotesis adalah asosiasi dari data, bukan penyebab yang terbukti.
          </p>
        </Section>
      )}

      {!!answer.recommendations?.length && (
        <Section title="Rekomendasi">
          <ul className="space-y-2">
            {answer.recommendations.map((r, i) => (
              <li key={i} className="border border-hairline bg-surface-warm/60 p-3">
                <p>{r.text}</p>
                {r.type && hasRole("ANALYST") && draftFor !== i && (
                  <button
                    type="button"
                    onClick={() => setDraftFor(i)}
                    className="mt-2 inline-flex min-h-[32px] items-center gap-1.5 text-xs font-medium text-link hover:underline"
                  >
                    <FilePlus2 aria-hidden className="h-3.5 w-3.5" /> Buat draft rekomendasi
                  </button>
                )}
                {draftFor === i && (
                  <div className="mt-3">
                    <RecommendationDraftForm rec={r} answer={answer} onClose={() => setDraftFor(null)} />
                  </div>
                )}
              </li>
            ))}
          </ul>
        </Section>
      )}

      {!!answer.limitations?.length && (
        <Section title="Keterbatasan">
          <ul className="list-disc space-y-1 pl-5 text-xs text-ink-muted">
            {answer.limitations.map((x, i) => (
              <li key={i}>{x}</li>
            ))}
          </ul>
        </Section>
      )}

      {devMode && answer.workflow && (
        <Section title="Trace agent (developer mode)">
          <p className="font-mono text-xs text-ink-muted">
            Provider {answer.workflow.provider ?? "N/A"} · model {answer.workflow.model ?? "N/A"} ·{" "}
            {answer.workflow.tool_calls ?? 0} tool call
          </p>
          <ol className="mt-1.5 list-decimal pl-5 font-mono text-xs text-ink">
            {(answer.workflow.steps ?? []).map((s, i) => (
              <li key={i}>
                {s.node}: {s.status} ({s.duration_ms} ms)
              </li>
            ))}
          </ol>
        </Section>
      )}

      {hasEvidence && (
        <aside className="border border-hairline bg-surface-warm/60 p-3.5" aria-label="Panel bukti">
          <p className="mb-0.5 font-mono text-[10px] uppercase tracking-[0.06em] text-eyebrow-red">Verifikasi</p>
          <h3 className="mb-2.5 text-sm font-medium text-ink">Bukti</h3>
          <EvidencePanel evidence={answer.evidence} />
        </aside>
      )}
    </div>
  );
}
