"use client";

import { Database, FileText } from "lucide-react";
import type { Schemas } from "@/lib/api";
import { formatNumber } from "@/lib/format";

type Evidence = Schemas["Evidence"];
type Analytics = Schemas["AnalyticsEvidenceOut"];

function cell(v: unknown): string {
  if (v === null || v === undefined) return "—";
  if (typeof v === "number") return formatNumber(v, Number.isInteger(v) ? 0 : 2);
  if (typeof v === "object") return JSON.stringify(v);
  return String(v);
}

function AnalyticsItem({ e }: { e: Analytics }) {
  const cols = (e.columns ?? []).slice(0, 8);
  const rows = (e.rows ?? []).slice(0, 10) as Record<string, unknown>[];
  return (
    <li id={`ev-${e.evidence_id}`} className="rounded-lg border border-line p-3">
      <p className="flex items-center gap-2 text-sm font-medium">
        <Database aria-hidden className="h-3.5 w-3.5 text-accent" />
        <span className="rounded bg-accent/10 px-1.5 text-xs text-accent">{e.evidence_id}</span> {e.title}
      </p>
      <p className="mt-1 text-xs text-muted">
        {formatNumber(e.row_count)} baris{e.truncated ? " (dipotong sesuai batas)" : ""} · {formatNumber(e.duration_ms)} ms · query {e.query_id}
      </p>
      <details className="mt-2">
        <summary className="cursor-pointer text-xs text-accent">Lihat SQL</summary>
        <pre className="mt-1 max-h-56 overflow-auto whitespace-pre-wrap rounded bg-bg p-2 text-xs">{e.sql}</pre>
        {e.params && Object.keys(e.params).length > 0 && <pre className="mt-1 overflow-auto rounded bg-bg p-2 text-xs">params: {JSON.stringify(e.params)}</pre>}
      </details>
      {rows.length > 0 && cols.length > 0 && (
        <details className="mt-1">
          <summary className="cursor-pointer text-xs text-accent">Lihat data ({rows.length} baris pertama)</summary>
          <div className="mt-1 overflow-x-auto">
            <table className="text-xs">
              <thead>
                <tr>{cols.map((c) => <th key={c} scope="col" className="px-1.5 py-1 text-left font-medium text-muted">{c}</th>)}</tr>
              </thead>
              <tbody>
                {rows.map((r, i) => (
                  <tr key={i} className="border-t border-line">{cols.map((c) => <td key={c} className="whitespace-nowrap px-1.5 py-1">{cell(r[c])}</td>)}</tr>
                ))}
              </tbody>
            </table>
          </div>
        </details>
      )}
    </li>
  );
}

export function EvidencePanel({ evidence }: { evidence: Evidence | null | undefined }) {
  const analytics = evidence?.analytics ?? [];
  const documents = evidence?.documents ?? [];
  if (analytics.length === 0 && documents.length === 0) {
    return <p className="text-sm text-muted">Tidak ada bukti data atau dokumen untuk jawaban ini.</p>;
  }
  return (
    <div className="space-y-4">
      {analytics.length > 0 && (
        <section>
          <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-muted">Bukti data (SQL)</h3>
          <ul className="space-y-2">{analytics.map((e) => <AnalyticsItem key={e.evidence_id} e={e} />)}</ul>
        </section>
      )}
      {documents.length > 0 && (
        <section>
          <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-muted">Sitasi SOP</h3>
          <ul className="space-y-2">
            {documents.map((d) => (
              <li key={d.citation_id} id={`ev-${d.citation_id}`} className="rounded-lg border border-line p-3">
                <p className="flex items-center gap-2 text-sm font-medium">
                  <FileText aria-hidden className="h-3.5 w-3.5 text-success" />
                  <span className="rounded bg-success/10 px-1.5 text-xs text-success">{d.citation_id}</span>
                  {d.title} § {d.section}
                </p>
                <blockquote className="mt-1 border-l-2 border-line pl-2 text-xs text-ink">{d.snippet}</blockquote>
                <p className="mt-1 text-xs text-muted">versi {d.version} · pencarian {d.retrieval} · skor {formatNumber(d.score as number | null, 2)}</p>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
