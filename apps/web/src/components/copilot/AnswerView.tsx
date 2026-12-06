"use client";

import { AlertTriangle, FilePlus2 } from "lucide-react";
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
    <span className="ml-1 inline-flex gap-1">
      {ids.map((id) => (
        <a key={id} href={`#ev-${id}`} className="rounded bg-bg px-1 text-xs text-accent hover:underline">[{id}]</a>
      ))}
    </span>
  );
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="mt-3">
      <h3 className="text-xs font-semibold uppercase tracking-wide text-muted">{title}</h3>
      <div className="mt-1 text-sm">{children}</div>
    </section>
  );
}

export function AnswerView({ answer, devMode }: { answer: Answer; devMode: boolean }) {
  const { hasRole } = useAuth();
  const [draftFor, setDraftFor] = useState<number | null>(null);
  const [tone, label] = STATUS[answer.status] ?? ["neutral", answer.status];
  const f = (answer.filters_applied ?? {}) as Record<string, string | null>;
  const scope = [`${formatDate(f.date_from)}–${formatDate(f.date_to)}`, f.region, f.warehouse_id, f.category].filter(Boolean).join(" · ");

  return (
    <div className="grid grid-cols-1 gap-4 xl:grid-cols-5">
      <article className="xl:col-span-3">
        <div className="flex flex-wrap items-center gap-2">
          <StatusBadge tone={tone}>{label}</StatusBadge>
          <span className="text-xs text-muted">Intent: {answer.intent} · Filter: {scope}</span>
        </div>
        {answer.status === "ai_unavailable" && (
          <p role="note" className="mt-2 flex gap-2 rounded-md border border-warning/40 bg-warning/10 p-2 text-xs">
            <AlertTriangle aria-hidden className="h-4 w-4 text-warning" /> Model AI tidak tersedia. Ringkasan disusun otomatis dari data; dashboard tetap berfungsi normal.
          </p>
        )}
        <Section title="Ringkasan"><p className="whitespace-pre-wrap">{answer.summary}</p></Section>
        {!!answer.facts?.length && (
          <Section title="Temuan dari data">
            <ul className="list-disc space-y-1 pl-5">{answer.facts.map((x, i) => <li key={i}>{x.text}<Refs ids={x.evidence_ids} /></li>)}</ul>
          </Section>
        )}
        {!!answer.sop_references?.length && (
          <Section title="Referensi SOP">
            <ul className="list-disc space-y-1 pl-5">{answer.sop_references.map((x, i) => <li key={i}>{x.text}<Refs ids={x.citation_ids} /></li>)}</ul>
          </Section>
        )}
        {!!answer.hypotheses?.length && (
          <Section title="Kemungkinan penyebab (hipotesis)">
            <ul className="list-disc space-y-1 pl-5">
              {answer.hypotheses.map((x, i) => (
                <li key={i}>{x.text} <span className="text-xs text-muted">(keyakinan {CONFIDENCE[x.confidence ?? ""] ?? x.confidence ?? "N/A"})</span><Refs ids={x.evidence_ids} /></li>
              ))}
            </ul>
            <p className="mt-1 text-xs text-muted">Hipotesis adalah asosiasi dari data, bukan penyebab yang terbukti.</p>
          </Section>
        )}
        {!!answer.recommendations?.length && (
          <Section title="Rekomendasi">
            <ul className="space-y-2">
              {answer.recommendations.map((r, i) => (
                <li key={i}>
                  <p>{r.text}</p>
                  {r.type && hasRole("ANALYST") && draftFor !== i && (
                    <button type="button" onClick={() => setDraftFor(i)} className="mt-1 inline-flex items-center gap-1 text-xs text-accent hover:underline">
                      <FilePlus2 aria-hidden className="h-3.5 w-3.5" /> Buat draft rekomendasi
                    </button>
                  )}
                  {draftFor === i && <div className="mt-2"><RecommendationDraftForm rec={r} answer={answer} onClose={() => setDraftFor(null)} /></div>}
                </li>
              ))}
            </ul>
          </Section>
        )}
        {!!answer.limitations?.length && (
          <Section title="Keterbatasan">
            <ul className="list-disc space-y-1 pl-5 text-muted">{answer.limitations.map((x, i) => <li key={i}>{x}</li>)}</ul>
          </Section>
        )}
        {devMode && answer.workflow && (
          <Section title="Trace agent (developer mode)">
            <p className="text-xs text-muted">Provider {answer.workflow.provider ?? "N/A"} · model {answer.workflow.model ?? "N/A"} · {answer.workflow.tool_calls ?? 0} tool call</p>
            <ol className="mt-1 list-decimal pl-5 text-xs">
              {(answer.workflow.steps ?? []).map((s, i) => <li key={i}>{s.node}: {s.status} ({s.duration_ms} ms)</li>)}
            </ol>
          </Section>
        )}
      </article>
      <aside className="xl:col-span-2" aria-label="Panel bukti">
        <h3 className="mb-2 text-sm font-semibold">Bukti</h3>
        <EvidencePanel evidence={answer.evidence} />
      </aside>
    </div>
  );
}
