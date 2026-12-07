"use client";

import { Loader2, Send, Settings } from "lucide-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useRef, useState } from "react";
import { AnswerView } from "@/components/copilot/AnswerView";
import { Card, EmptyState, ErrorState, PageHeader } from "@/components/ui/basics";
import { btnOutline, btnPrimary } from "@/components/ui/controls";
import { apiFetch, ApiError, type Schemas } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { askCopilot, type CopilotAnswer, type ProgressEvent } from "@/lib/copilotStream";
import { useFilters } from "@/lib/filters";
import { useApi } from "@/lib/useApi";

const SUGGESTIONS: Record<string, string[]> = {
  Inventory: [
    "SKU mana yang paling berisiko stockout dalam 7 hari ke depan?",
    "Bagaimana aturan menghitung stock cover dan kapan SKU harus dieskalasi?",
  ],
  Logistics: [
    "Mengapa shipment terlambat meningkat? Bandingkan carrier, warehouse asal, dan wilayah tujuan.",
  ],
  Procurement: [
    "Supplier mana yang performanya paling rendah? Pisahkan keterlambatan dan kekurangan kuantitas.",
    "Tampilkan PO overdue dan partial receipt.",
  ],
  Reports: ["Berikan ringkasan kondisi supply chain untuk filter aktif."],
};

interface Turn {
  question: string;
  answer?: CopilotAnswer;
  error?: ApiError;
  progress: ProgressEvent[];
}

export default function CopilotPage() {
  const { hasRole } = useAuth();
  const { filters, withFilters, error: filterError } = useFilters();
  const params = useSearchParams();
  const activeModel = useApi<Schemas["ActiveModelResponse"]>(hasRole("ANALYST") ? "/copilot/model" : null);
  const [question, setQuestion] = useState(params.get("q") ?? "");
  const [mode, setMode] = useState<"concise" | "detailed">("concise");
  const [devMode, setDevMode] = useState(false);
  const [turns, setTurns] = useState<Turn[]>([]);
  const [busy, setBusy] = useState(false);
  const sessionId = useRef<string | null>(null);

  if (!hasRole("ANALYST")) {
    return (
      <Card>
        <EmptyState title="Copilot membutuhkan role Analyst atau lebih tinggi." />
      </Card>
    );
  }

  async function ask(q: string) {
    const text = q.trim();
    if (!text || busy || filterError) return;
    setBusy(true);
    setQuestion("");
    const index = turns.length;
    setTurns((t) => [...t, { question: text, progress: [] }]);
    const patch = (p: Partial<Turn>) => setTurns((t) => t.map((x, i) => (i === index ? { ...x, ...p } : x)));
    try {
      if (!sessionId.current) {
        const s = await apiFetch<Schemas["SessionCreateResponse"]>("/copilot/sessions", {
          method: "POST",
          body: { title: text.slice(0, 80) },
        });
        sessionId.current = s.session_id;
      }
      const answer = await askCopilot(sessionId.current, { question: text, filters, response_mode: mode }, (p) =>
        setTurns((t) => t.map((x, i) => (i === index ? { ...x, progress: [...x.progress, p] } : x))),
      );
      patch({ answer });
    } catch (e) {
      patch({ error: e instanceof ApiError ? e : new ApiError(0, "ERROR", String(e)) });
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <PageHeader
        eyebrow="Decision Support"
        title="AI Copilot"
        description="Pertanyaan dijawab dengan data dari view analytics (read-only) dan SOP demo. Filter global aktif ikut dipakai. Angka KPI dihitung oleh sistem, bukan oleh model."
        actions={
          <div className="flex flex-wrap items-center gap-2">
            {activeModel.data && (
              <span className="rounded-none border border-hairline bg-canvas px-3 py-2 font-mono text-xs text-ink-muted">
                Model aktif:{" "}
                <span className="font-medium text-ink">
                  {activeModel.data.configured
                    ? `${activeModel.data.provider} · ${activeModel.data.model}`
                    : "Belum dikonfigurasi"}
                </span>
              </span>
            )}
            {hasRole("MANAGER") && (
              <Link
                href={withFilters("/admin?tab=model")}
                className={`${btnOutline} min-h-[44px] sm:min-h-[44px]`}
              >
                <Settings aria-hidden className="h-3.5 w-3.5" />
                Ganti model
              </Link>
            )}
          </div>
        }
      />
      <Card variant="elevated" eyebrow="Prompt Workspace">
        <form
          onSubmit={(e) => {
            e.preventDefault();
            void ask(question);
          }}
          className="flex flex-col gap-3"
        >
          <label
            htmlFor="q"
            className="font-mono text-[11px] uppercase tracking-[0.04em] text-navy-teal"
          >
            Pertanyaan
          </label>
          <textarea
            id="q"
            rows={3}
            maxLength={1000}
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                void ask(question);
              }
            }}
            className="rounded-none border border-input-border bg-canvas p-3 text-sm text-ink placeholder:text-ink-muted focus:border-link"
            placeholder="Contoh: SKU mana yang paling berisiko stockout dalam 7 hari?"
          />
          <div className="flex flex-wrap items-center gap-4">
            <button type="submit" disabled={busy || !question.trim() || !!filterError} className={btnPrimary}>
              {busy ? <Loader2 aria-hidden className="h-4 w-4 animate-spin" /> : <Send aria-hidden className="h-4 w-4" />}{" "}
              Kirim
            </button>
            <label className="flex min-h-[36px] cursor-pointer items-center gap-2 text-xs text-ink">
              <input
                type="checkbox"
                checked={mode === "detailed"}
                onChange={(e) => setMode(e.target.checked ? "detailed" : "concise")}
                className="h-4 w-4 rounded-none accent-navy-teal"
              />
              Jawaban detail
            </label>
            <label className="flex min-h-[36px] cursor-pointer items-center gap-2 text-xs text-ink">
              <input
                type="checkbox"
                checked={devMode}
                onChange={(e) => setDevMode(e.target.checked)}
                className="h-4 w-4 rounded-none accent-navy-teal"
              />
              Developer mode (trace)
            </label>
            {filterError && (
              <span role="alert" className="font-mono text-xs text-critical">
                {filterError}
              </span>
            )}
          </div>
        </form>
        <div className="mt-5 grid gap-3 border-t border-hairline pt-4 md:grid-cols-2">
          {Object.entries(SUGGESTIONS).map(([group, items]) => (
            <div key={group}>
              <p className="mb-1.5 font-mono text-[11px] uppercase tracking-[0.05em] text-navy-teal">{group}</p>
              <div className="flex flex-col gap-1.5">
                {items.map((s) => (
                  <button
                    key={s}
                    type="button"
                    disabled={busy}
                    onClick={() => void ask(s)}
                    className="min-h-[40px] rounded-none border border-hairline bg-surface-warm px-3 py-2 text-left text-xs leading-relaxed text-ink transition-colors hover:border-navy-teal hover:bg-canvas disabled:opacity-50"
                  >
                    {s}
                  </button>
                ))}
              </div>
            </div>
          ))}
        </div>
      </Card>

      <div className="mt-6 space-y-4" aria-live="polite">
        {turns.length === 0 && (
          <Card variant="warm">
            <EmptyState
              title="Belum ada pertanyaan."
              description={
                activeModel.data && activeModel.data.provider !== "ollama"
                  ? `Menggunakan provider ${activeModel.data.provider} (${activeModel.data.model}). Pilih salah satu contoh atau ketik pertanyaan Anda.`
                  : "Model lokal berjalan di CPU, jadi analisis bisa memerlukan 20 sampai 90 detik."
              }
            />
          </Card>
        )}
        {turns.map((t, i) => (
          <Card key={i} eyebrow="Sesi Analisis" title={t.question}>
            {!t.answer && !t.error && (
              <div aria-busy="true" className="text-sm text-ink-muted">
                <p className="flex items-center gap-2 font-medium text-ink">
                  <Loader2 aria-hidden className="h-4 w-4 animate-spin text-navy-teal" /> Menganalisis…
                </p>
                <ol className="mt-2 list-decimal space-y-1 pl-5 font-mono text-xs text-ink-muted">
                  {t.progress.map((p, j) => (
                    <li key={j}>
                      {p.node}: {p.message ?? p.status}
                    </li>
                  ))}
                </ol>
              </div>
            )}
            {t.error && <ErrorState error={t.error} />}
            {t.answer && <AnswerView answer={t.answer} devMode={devMode} />}
          </Card>
        ))}
      </div>
    </>
  );
}
