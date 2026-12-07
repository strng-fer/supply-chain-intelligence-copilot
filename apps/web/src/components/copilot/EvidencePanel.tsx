"use client";

import { Database, FileText } from "lucide-react";
import type { Schemas } from "@/lib/api";
import { formatNumber } from "@/lib/format";

type Evidence = Schemas["Evidence"];
type Analytics = Schemas["AnalyticsEvidenceOut"];

function cell(v: unknown): string {
  if (v === null || v === undefined) return "-";
  if (typeof v === "number") return formatNumber(v, Number.isInteger(v) ? 0 : 2);
  if (typeof v === "object") return JSON.stringify(v);
  return String(v);
}

function AnalyticsItem({ e }: { e: Analytics }) {
  const cols = (e.columns ?? []).slice(0, 8);
  const rows = (e.rows ?? []).slice(0, 10) as Record<string, unknown>[];
  return (
    <li id={`ev-${e.evidence_id}`} className="rounded-none border border-hairline bg-canvas p-3.5">
      <p className="flex flex-wrap items-center gap-2 text-sm font-medium text-ink">
        <Database aria-hidden className="h-3.5 w-3.5 shrink-0 text-navy-teal" />
        <span className="border border-[#bdd4ea] bg-surface-ice px-1.5 py-0.5 font-mono text-[11px] text-[#015aa3]">
          {e.evidence_id}
        </span>
        <span>{e.title}</span>
      </p>
      <p className="mt-1.5 font-mono text-xs text-ink-muted">
        {formatNumber(e.row_count)} baris{e.truncated ? " (dipotong sesuai batas)" : ""} · {formatNumber(e.duration_ms)}{" "}
        ms · query {e.query_id}
      </p>
      <details className="mt-2.5">
        <summary className="cursor-pointer font-mono text-xs font-medium text-link hover:underline">Lihat SQL</summary>
        <pre
          data-surface="dark"
          className="mt-2 max-h-60 overflow-auto whitespace-pre-wrap border border-navy-panel bg-navy-deep p-3 font-mono text-xs text-ink-pale"
        >
          {e.sql}
        </pre>
        {e.params && Object.keys(e.params).length > 0 && (
          <pre
            data-surface="dark"
            className="mt-1.5 overflow-auto border border-navy-panel bg-navy-card p-2.5 font-mono text-xs text-ink-pale"
          >
            params: {JSON.stringify(e.params)}
          </pre>
        )}
      </details>
      {rows.length > 0 && cols.length > 0 && (
        <details className="mt-2">
          <summary className="cursor-pointer font-mono text-xs font-medium text-link hover:underline">
            Lihat data ({rows.length} baris pertama)
          </summary>
          <div className="mt-2 overflow-x-auto border border-hairline bg-canvas">
            <table className="w-full border-collapse text-xs">
              <thead>
                <tr className="border-b border-hairline bg-surface-warm">
                  {cols.map((c) => (
                    <th key={c} scope="col" className="whitespace-nowrap px-2 py-1.5 text-left font-mono text-[11px] font-medium text-navy-teal">
                      {c}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {rows.map((r, i) => (
                  <tr key={i} className="border-t border-hairline">
                    {cols.map((c) => (
                      <td key={c} className="whitespace-nowrap px-2 py-1.5 font-mono text-[11px]">
                        {cell(r[c])}
                      </td>
                    ))}
                  </tr>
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
    return <p className="text-sm text-ink-muted">Tidak ada bukti data atau dokumen untuk jawaban ini.</p>;
  }
  return (
    <div className="space-y-4">
      {analytics.length > 0 && (
        <section>
          <h3 className="mb-2 font-mono text-[11px] font-medium uppercase tracking-[0.06em] text-navy-teal">
            Bukti data (SQL)
          </h3>
          <ul className="space-y-2.5">
            {analytics.map((e) => (
              <AnalyticsItem key={e.evidence_id} e={e} />
            ))}
          </ul>
        </section>
      )}
      {documents.length > 0 && (
        <section>
          <h3 className="mb-2 font-mono text-[11px] font-medium uppercase tracking-[0.06em] text-navy-teal">
            Sitasi SOP
          </h3>
          <ul className="space-y-2.5">
            {documents.map((d) => (
              <li key={d.citation_id} id={`ev-${d.citation_id}`} className="rounded-none border border-hairline bg-canvas p-3.5">
                <p className="flex flex-wrap items-center gap-2 text-sm font-medium text-ink">
                  <FileText aria-hidden className="h-3.5 w-3.5 shrink-0 text-success" />
                  <span className="border border-[#9ed6c4] bg-[#ebf7f3] px-1.5 py-0.5 font-mono text-[11px] text-[#006644]">
                    {d.citation_id}
                  </span>
                  <span>
                    {d.title} § {d.section}
                  </span>
                </p>
                <blockquote className="mt-2 border-l-2 border-navy-teal pl-3 text-xs leading-relaxed text-ink">
                  {d.snippet}
                </blockquote>
                <p className="mt-2 font-mono text-[11px] text-ink-muted">
                  versi {d.version} · pencarian {d.retrieval} · skor {formatNumber(d.score as number | null, 2)}
                </p>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
