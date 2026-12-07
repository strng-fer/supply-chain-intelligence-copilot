"use client";

import {
  Archive,
  ArchiveRestore,
  FileText,
  History,
  LayoutList,
  Loader2,
  Send,
  Settings,
  X,
} from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { AnswerView } from "@/components/copilot/AnswerView";
import { SessionSidebar } from "@/components/copilot/SessionSidebar";
import { SessionSummaryCard } from "@/components/copilot/SessionSummaryCard";
import { Card, EmptyState, ErrorState, LoadingSkeleton, PageHeader } from "@/components/ui/basics";
import { btnDark, btnOutline, btnPrimary } from "@/components/ui/controls";
import { apiFetch, ApiError, type Schemas } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { askCopilot, type CopilotAnswer, type ProgressEvent } from "@/lib/copilotStream";
import { useFilters } from "@/lib/filters";
import { formatDateTime } from "@/lib/format";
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
  createdAt?: string;
  answer?: CopilotAnswer;
  error?: ApiError;
  progress: ProgressEvent[];
}

function messagesToTurns(messages: Schemas["SessionMessage"][] | undefined): Turn[] {
  if (!messages?.length) return [];
  const out: Turn[] = [];
  let pendingQuestion: { text: string; createdAt: string } | null = null;
  for (const m of messages) {
    if (m.role === "user") {
      if (pendingQuestion) {
        out.push({ question: pendingQuestion.text, createdAt: pendingQuestion.createdAt, progress: [] });
      }
      pendingQuestion = { text: m.content, createdAt: m.created_at };
    } else if (m.role === "assistant") {
      const q = pendingQuestion?.text ?? m.answer?.question ?? "";
      const ts = pendingQuestion?.createdAt ?? m.created_at;
      pendingQuestion = null;
      out.push({
        question: q,
        createdAt: ts,
        answer: m.answer ?? undefined,
        progress: [],
      });
    }
  }
  if (pendingQuestion) {
    out.push({ question: pendingQuestion.text, createdAt: pendingQuestion.createdAt, progress: [] });
  }
  return out;
}

export default function CopilotPage() {
  const { user, hasRole } = useAuth();
  if (!hasRole("ANALYST")) {
    return (
      <Card>
        <EmptyState title="Copilot membutuhkan role Analyst atau lebih tinggi." />
      </Card>
    );
  }
  return <CopilotWorkspace key={user?.id ?? "anon"} />;
}

function CopilotWorkspace() {
  const { user, hasRole } = useAuth();
  const canUseCopilot = hasRole("ANALYST");
  const { filters, withFilters, error: filterError } = useFilters();
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const activeModel = useApi<Schemas["ActiveModelResponse"]>(canUseCopilot ? "/copilot/model" : null);

  const urlQ = params.get("q") ?? "";
  const [questionDraft, setQuestionDraft] = useState<string | null>(null);
  const question = questionDraft ?? urlQ;
  const [mode, setMode] = useState<"concise" | "detailed">("concise");
  const [devMode, setDevMode] = useState(false);
  const [showTemplates, setShowTemplates] = useState(false);
  const [turns, setTurns] = useState<Turn[]>([]);
  const [busy, setBusy] = useState(false);

  const [sessionId, setSessionId] = useState<string | null>(null);
  const [sessionTitle, setSessionTitle] = useState<string | null>(null);
  const [isArchived, setIsArchived] = useState(false);
  const [sessionLoading, setSessionLoading] = useState(false);
  const [sessionError, setSessionError] = useState<ApiError | null>(null);

  const [sessions, setSessions] = useState<Schemas["SessionSummary"][]>([]);
  const [activeCount, setActiveCount] = useState(0);
  const [archivedCount, setArchivedCount] = useState(0);
  const [sidebarTab, setSidebarTab] = useState<"active" | "archived">("active");
  const [sidebarSearch, setSidebarSearch] = useState("");
  const [sessionsLoading, setSessionsLoading] = useState(false);
  const [sessionsError, setSessionsError] = useState<ApiError | null>(null);
  const [busySessionId, setBusySessionId] = useState<string | null>(null);
  const [mobileDrawerOpen, setMobileDrawerOpen] = useState(false);

  const [sessionSummary, setSessionSummary] = useState<Schemas["SessionExecutiveSummary"] | null>(null);
  const [summaryOpen, setSummaryOpen] = useState(false);
  const [summaryLoading, setSummaryLoading] = useState(false);
  const [summaryError, setSummaryError] = useState<ApiError | null>(null);

  const chatEndRef = useRef<HTMLDivElement>(null);
  const summaryRef = useRef<HTMLDivElement>(null);
  const sessionIdRef = useRef<string | null>(null);

  useEffect(() => {
    sessionIdRef.current = sessionId;
  }, [sessionId]);

  const updateSessionUrl = useCallback(
    (nextSessionId: string | null) => {
      const next = new URLSearchParams(params.toString());
      next.delete("q");
      if (nextSessionId) next.set("session", nextSessionId);
      else next.delete("session");
      const qs = next.toString();
      router.replace(qs ? `${pathname}?${qs}` : pathname, { scroll: false });
    },
    [params, pathname, router],
  );

  const loadSessions = useCallback(
    async (tab = sidebarTab, q = sidebarSearch) => {
      if (!canUseCopilot || !user) return;
      setSessionsLoading(true);
      setSessionsError(null);
      try {
        const res = await apiFetch<Schemas["SessionListResponse"]>("/copilot/sessions", {
          query: { archived: tab, q: q.trim() || undefined },
        });
        setSessions(res.items ?? []);
        setActiveCount(res.active_count ?? 0);
        setArchivedCount(res.archived_count ?? 0);
      } catch (e) {
        setSessionsError(e instanceof ApiError ? e : new ApiError(0, "ERROR", String(e)));
      } finally {
        setSessionsLoading(false);
      }
    },
    [canUseCopilot, sidebarSearch, sidebarTab, user],
  );

  const openSession = useCallback(
    async (id: string, syncUrl = true) => {
      if (!canUseCopilot || busy) return;
      sessionIdRef.current = id;
      setSessionLoading(true);
      setSessionError(null);
      setSummaryError(null);
      setMobileDrawerOpen(false);
      try {
        const detail = await apiFetch<Schemas["SessionDetailResponse"]>(`/copilot/sessions/${encodeURIComponent(id)}`);
        setSessionId(detail.session_id);
        setSessionTitle(detail.title ?? null);
        setIsArchived(Boolean(detail.is_archived));
        setTurns(messagesToTurns(detail.messages));
        setSessionSummary(detail.session_summary ?? null);
        setSummaryOpen(Boolean(detail.session_summary));
        if (detail.is_archived) setSidebarTab("archived");
        if (syncUrl) updateSessionUrl(detail.session_id);
      } catch (e) {
        sessionIdRef.current = sessionId;
        setSessionError(e instanceof ApiError ? e : new ApiError(0, "ERROR", String(e)));
      } finally {
        setSessionLoading(false);
      }
    },
    [busy, canUseCopilot, sessionId, updateSessionUrl],
  );

  const startNewChat = useCallback(() => {
    if (busy) return;
    sessionIdRef.current = null;
    setSessionId(null);
    setSessionTitle(null);
    setIsArchived(false);
    setTurns([]);
    setQuestionDraft("");
    setSessionError(null);
    setSessionSummary(null);
    setSummaryOpen(false);
    setSummaryError(null);
    setShowTemplates(false);
    setMobileDrawerOpen(false);
    updateSessionUrl(null);
  }, [busy, updateSessionUrl]);

  // Load account session list when tab/search/user changes.
  useEffect(() => {
    if (!canUseCopilot || !user) return;
    const handle = setTimeout(() => {
      void loadSessions(sidebarTab, sidebarSearch);
    }, 120);
    return () => clearTimeout(handle);
  }, [canUseCopilot, user, sidebarTab, sidebarSearch, loadSessions]);

  // Restore session from ?session=... on initial mount or navigation.
  const urlSessionId = params.get("session");
  useEffect(() => {
    if (!canUseCopilot || !user || !urlSessionId || busy) return;
    if (urlSessionId !== sessionIdRef.current) {
      void openSession(urlSessionId, false);
    }
  }, [busy, canUseCopilot, user, urlSessionId, openSession]);

  // Escape closes mobile history drawer.
  useEffect(() => {
    if (!mobileDrawerOpen) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") setMobileDrawerOpen(false);
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [mobileDrawerOpen]);

  const completedTurnCount = useMemo(() => turns.filter((t) => Boolean(t.answer)).length, [turns]);

  async function ask(q: string) {
    const text = q.trim();
    if (!text || busy || filterError || isArchived) return;
    setBusy(true);
    setQuestionDraft("");
    setShowTemplates(false);
    const index = turns.length;
    const nowIso = new Date().toISOString();
    setTurns((t) => [...t, { question: text, createdAt: nowIso, progress: [] }]);
    const patch = (p: Partial<Turn>) => setTurns((t) => t.map((x, i) => (i === index ? { ...x, ...p } : x)));

    try {
      let sid = sessionIdRef.current;
      if (!sid) {
        const s = await apiFetch<Schemas["SessionCreateResponse"]>("/copilot/sessions", {
          method: "POST",
          body: { title: text.slice(0, 80) },
        });
        sid = s.session_id;
        sessionIdRef.current = sid;
        setSessionId(sid);
        setSessionTitle(text.slice(0, 80));
        setIsArchived(false);
        updateSessionUrl(sid);
      }
      const answer = await askCopilot(sid, { question: text, filters, response_mode: mode }, (p) =>
        setTurns((t) => t.map((x, i) => (i === index ? { ...x, progress: [...x.progress, p] } : x))),
      );
      patch({ answer });
      void loadSessions(sidebarTab, sidebarSearch);
      setTimeout(() => chatEndRef.current?.scrollIntoView({ behavior: "smooth", block: "end" }), 60);
    } catch (e) {
      patch({ error: e instanceof ApiError ? e : new ApiError(0, "ERROR", String(e)) });
    } finally {
      setBusy(false);
    }
  }

  async function handleRename(id: string, title: string) {
    setBusySessionId(id);
    try {
      const updated = await apiFetch<Schemas["SessionSummary"]>(`/copilot/sessions/${encodeURIComponent(id)}`, {
        method: "PUT",
        body: { title },
      });
      if (id === sessionId) setSessionTitle(updated.title ?? title);
      await loadSessions(sidebarTab, sidebarSearch);
    } finally {
      setBusySessionId(null);
    }
  }

  async function handleToggleArchive(id: string, archived: boolean) {
    setBusySessionId(id);
    try {
      await apiFetch<Schemas["SessionSummary"]>(`/copilot/sessions/${encodeURIComponent(id)}`, {
        method: "PUT",
        body: { archived },
      });
      if (id === sessionId) {
        setIsArchived(archived);
        setSidebarTab(archived ? "archived" : "active");
      }
      await loadSessions(archived && id === sessionId ? "archived" : sidebarTab, sidebarSearch);
    } finally {
      setBusySessionId(null);
    }
  }

  async function handleDelete(id: string) {
    if (busy && id === sessionId) return;
    setBusySessionId(id);
    try {
      await apiFetch<Schemas["SessionDeleteResponse"]>(`/copilot/sessions/${encodeURIComponent(id)}`, {
        method: "DELETE",
      });
      if (id === sessionId) {
        startNewChat();
      }
      await loadSessions(sidebarTab, sidebarSearch);
    } finally {
      setBusySessionId(null);
    }
  }

  async function handleCreateSummary() {
    if (!sessionId || busy || summaryLoading || completedTurnCount === 0) return;
    setSummaryLoading(true);
    setSummaryError(null);
    setSummaryOpen(true);
    setTimeout(() => summaryRef.current?.scrollIntoView({ behavior: "smooth", block: "nearest" }), 60);
    try {
      const res = await apiFetch<Schemas["SessionExecutiveSummary"]>(
        `/copilot/sessions/${encodeURIComponent(sessionId)}/summary`,
        { method: "POST" },
      );
      setSessionSummary(res);
      if (!sessionTitle && res.title) setSessionTitle(res.title);
      void loadSessions(sidebarTab, sidebarSearch);
    } catch (e) {
      setSummaryError(e instanceof ApiError ? e : new ApiError(0, "ERROR", String(e)));
    } finally {
      setSummaryLoading(false);
    }
  }

  if (!canUseCopilot) {
    return (
      <Card>
        <EmptyState title="Copilot membutuhkan role Analyst atau lebih tinggi." />
      </Card>
    );
  }

  const sidebarNode = (
    <SessionSidebar
      accountName={user?.display_name ?? user?.username ?? "Akun"}
      accountRole={user?.role ?? "ANALYST"}
      sessions={sessions}
      activeSessionId={sessionId}
      tab={sidebarTab}
      activeCount={activeCount}
      archivedCount={archivedCount}
      search={sidebarSearch}
      loading={sessionsLoading}
      error={sessionsError}
      busySessionId={busySessionId}
      onTabChange={setSidebarTab}
      onSearchChange={setSidebarSearch}
      onRetry={() => void loadSessions(sidebarTab, sidebarSearch)}
      onNewChat={startNewChat}
      onSelectSession={(id) => void openSession(id)}
      onRenameSession={handleRename}
      onToggleArchive={handleToggleArchive}
      onDeleteSession={handleDelete}
    />
  );

  return (
    <>
      <PageHeader
        eyebrow="Decision Support"
        title="AI Copilot"
        description="Tanya jawab interaktif berbasis data analytics (read-only) dan SOP. Riwayat percakapan tersimpan dan terarsip per akun."
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => setMobileDrawerOpen(true)}
              className={`${btnOutline} lg:hidden`}
            >
              <History aria-hidden className="h-4 w-4" />
              Riwayat ({activeCount + archivedCount})
            </button>
            <button
              type="button"
              disabled={!sessionId || busy || summaryLoading || completedTurnCount === 0}
              onClick={() => void handleCreateSummary()}
              title={
                completedTurnCount === 0
                  ? "Kirim minimal satu pertanyaan di sesi ini untuk membuat ringkasan."
                  : "Buat ringkasan menyeluruh dari seluruh percakapan di sesi ini"
              }
              className={btnDark}
            >
              {summaryLoading ? (
                <Loader2 aria-hidden className="h-4 w-4 animate-spin" />
              ) : (
                <FileText aria-hidden className="h-4 w-4" />
              )}
              Create Summary
            </button>
            {activeModel.data && (
              <span className="rounded-none border border-hairline bg-canvas px-3 py-2 font-mono text-xs text-ink-muted">
                Model:{" "}
                <span className="font-medium text-ink">
                  {activeModel.data.configured
                    ? `${activeModel.data.provider} · ${activeModel.data.model}`
                    : "Belum dikonfigurasi"}
                </span>
              </span>
            )}
            {hasRole("MANAGER") && (
              <Link href={withFilters("/admin?tab=model")} className={`${btnOutline} min-h-[44px] sm:min-h-[40px]`}>
                <Settings aria-hidden className="h-3.5 w-3.5" />
                Ganti model
              </Link>
            )}
          </div>
        }
      />

      {mobileDrawerOpen && (
        <div className="fixed inset-0 z-40 lg:hidden" role="dialog" aria-modal="true" aria-label="Riwayat sesi">
          <button
            type="button"
            className="absolute inset-0 bg-navy-deep/60"
            aria-label="Tutup riwayat sesi"
            onClick={() => setMobileDrawerOpen(false)}
          />
          <div className="absolute inset-y-0 left-0 flex w-80 max-w-[90vw] flex-col bg-canvas shadow-2xl">
            <div className="flex items-center justify-between border-b border-hairline px-3.5 py-2.5">
              <span className="font-mono text-xs uppercase tracking-[0.06em] text-navy-teal">Riwayat & Arsip Sesi</span>
              <button
                type="button"
                onClick={() => setMobileDrawerOpen(false)}
                aria-label="Tutup riwayat sesi"
                className="inline-flex min-h-[40px] min-w-[40px] items-center justify-center border border-hairline text-ink hover:bg-surface-warm"
              >
                <X aria-hidden className="h-4 w-4" />
              </button>
            </div>
            <div className="min-h-0 flex-1">{sidebarNode}</div>
          </div>
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-[300px_minmax(0,1fr)]">
        <aside className="hidden lg:block lg:h-[calc(100vh-14rem)] lg:min-h-[560px]" aria-label="Daftar sesi Copilot">
          {sidebarNode}
        </aside>

        <section
          aria-label="Workspace chat Copilot"
          className="flex min-h-[560px] min-w-0 flex-col border border-hairline bg-canvas shadow-[var(--shadow-level-1)] lg:h-[calc(100vh-14rem)]"
        >
          <header className="flex flex-wrap items-center justify-between gap-2 border-b border-hairline bg-surface-warm px-4 py-2.5">
            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-2">
                <p className="truncate text-sm font-medium text-ink">
                  {sessionTitle || (sessionId ? "Sesi Analisis" : "Percakapan Baru")}
                </p>
                {isArchived && (
                  <span className="border border-[#cfd6d9] bg-surface-stone px-2 py-0.5 font-mono text-[10px] uppercase text-ink-muted-strong">
                    Diarsipkan
                  </span>
                )}
              </div>
              <p className="font-mono text-[11px] text-ink-muted">
                {sessionId ? `${completedTurnCount} giliran analisis tersimpan` : "Otomatis tersimpan ke riwayat akun"}
              </p>
            </div>

            {sessionId && (
              <div className="flex flex-wrap items-center gap-2">
                {sessionSummary && !summaryOpen && (
                  <button
                    type="button"
                    onClick={() => setSummaryOpen(true)}
                    className={`${btnOutline} min-h-[36px] px-3 py-1 text-xs sm:min-h-[34px]`}
                  >
                    <FileText aria-hidden className="h-3.5 w-3.5" /> Lihat ringkasan
                  </button>
                )}
                <button
                  type="button"
                  disabled={busySessionId === sessionId}
                  onClick={() => void handleToggleArchive(sessionId, !isArchived)}
                  className={`${btnOutline} min-h-[36px] px-3 py-1 text-xs sm:min-h-[34px]`}
                >
                  {isArchived ? (
                    <>
                      <ArchiveRestore aria-hidden className="h-3.5 w-3.5" /> Pulihkan
                    </>
                  ) : (
                    <>
                      <Archive aria-hidden className="h-3.5 w-3.5" /> Arsipkan
                    </>
                  )}
                </button>
              </div>
            )}
          </header>

          <div className="flex-1 overflow-y-auto bg-surface-warm/40 p-4 space-y-5" aria-live="polite">
            {sessionLoading && <LoadingSkeleton rows={5} label="Memuat percakapan sesi..." />}
            {!sessionLoading && sessionError && (
              <ErrorState error={sessionError} onRetry={() => sessionId && void openSession(sessionId, false)} />
            )}

            {!sessionLoading && !sessionError && turns.length === 0 && (
              <div className="mx-auto max-w-3xl space-y-5 py-4">
                <div className="border border-hairline bg-canvas p-5">
                  <p className="font-mono text-[11px] uppercase tracking-[0.06em] text-eyebrow-red">
                    Halo, {user?.display_name || user?.username}
                  </p>
                  <h2 className="mt-1 text-base font-medium text-ink">
                    Tanyakan apa saja soal performa supply chain Anda
                  </h2>
                  <p className="mt-1.5 text-sm leading-relaxed text-ink-muted">
                    {activeModel.data && activeModel.data.provider !== "ollama"
                      ? `Terhubung dengan ${activeModel.data.provider} (${activeModel.data.model}). Ketik pertanyaan bebas atau pilih topik cepat di bawah.`
                      : "Model lokal berjalan di CPU, analisis dapat memakan waktu 20 sampai 90 detik. Ketik pertanyaan atau pilih topik cepat di bawah."}
                  </p>
                </div>

                <div className="grid gap-3 md:grid-cols-2">
                  {Object.entries(SUGGESTIONS).map(([group, items]) => (
                    <div key={group} className="border border-hairline bg-canvas p-3.5">
                      <p className="mb-2 font-mono text-[11px] uppercase tracking-[0.05em] text-navy-teal">{group}</p>
                      <div className="flex flex-col gap-1.5">
                        {items.map((s) => (
                          <button
                            key={s}
                            type="button"
                            disabled={busy}
                            onClick={() => void ask(s)}
                            className="min-h-[42px] border border-hairline bg-surface-warm px-3 py-2 text-left text-xs leading-relaxed text-ink transition-colors hover:border-navy-teal hover:bg-canvas disabled:opacity-50"
                          >
                            {s}
                          </button>
                        ))}
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {!sessionLoading &&
              turns.map((t, i) => (
                <div key={i} className="space-y-3">
                  <div className="flex justify-end">
                    <div
                      data-surface="dark"
                      className="max-w-[85%] bg-navy-deep px-4 py-3 text-sm leading-relaxed text-white sm:max-w-[75%]"
                    >
                      <p className="whitespace-pre-wrap">{t.question}</p>
                      {t.createdAt && (
                        <p className="mt-1.5 text-right font-mono text-[10px] text-ink-subtle">
                          {formatDateTime(t.createdAt)}
                        </p>
                      )}
                    </div>
                  </div>

                  <div className="flex justify-start">
                    <div className="w-full max-w-[96%] border border-hairline bg-canvas p-4 sm:p-5">
                      {!t.answer && !t.error && (
                        <div aria-busy="true" className="text-sm text-ink-muted">
                          <p className="flex items-center gap-2 font-medium text-ink">
                            <Loader2 aria-hidden className="h-4 w-4 animate-spin text-navy-teal" /> Sedang menganalisis…
                          </p>
                          {t.progress.length > 0 && (
                            <ol className="mt-2 list-decimal space-y-1 pl-5 font-mono text-xs text-ink-muted">
                              {t.progress.map((p, j) => (
                                <li key={j}>
                                  {p.node}: {p.message ?? p.status}
                                </li>
                              ))}
                            </ol>
                          )}
                        </div>
                      )}
                      {t.error && <ErrorState error={t.error} />}
                      {t.answer && <AnswerView answer={t.answer} devMode={devMode} />}
                    </div>
                  </div>
                </div>
              ))}

            {(summaryOpen || summaryLoading || summaryError) && (
              <div ref={summaryRef}>
                <SessionSummaryCard
                  summary={sessionSummary}
                  loading={summaryLoading}
                  error={summaryError}
                  onRegenerate={() => void handleCreateSummary()}
                  onClose={() => setSummaryOpen(false)}
                />
              </div>
            )}

            <div ref={chatEndRef} />
          </div>

          <footer className="border-t border-hairline bg-canvas p-3 sm:p-4">
            {isArchived ? (
              <div className="flex flex-wrap items-center justify-between gap-3 border border-hairline bg-surface-warm p-3 text-xs text-ink">
                <p>
                  Sesi ini tersimpan di arsip. Pulihkan jika Anda ingin mengajukan pertanyaan lanjutan, atau buat
                  ringkasan sesi.
                </p>
                <div className="flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    disabled={!sessionId || summaryLoading || completedTurnCount === 0}
                    onClick={() => void handleCreateSummary()}
                    className={btnDark}
                  >
                    <FileText aria-hidden className="h-4 w-4" /> Create Summary
                  </button>
                  <button
                    type="button"
                    disabled={!sessionId || busySessionId === sessionId}
                    onClick={() => sessionId && void handleToggleArchive(sessionId, false)}
                    className={btnOutline}
                  >
                    <ArchiveRestore aria-hidden className="h-4 w-4" /> Pulihkan sesi
                  </button>
                </div>
              </div>
            ) : (
              <div className="space-y-2.5">
                {showTemplates && (
                  <div className="max-h-52 overflow-y-auto border border-hairline bg-surface-warm p-3">
                    <div className="mb-2 flex items-center justify-between">
                      <span className="font-mono text-[11px] uppercase tracking-[0.05em] text-navy-teal">
                        Pilih Pertanyaan Template
                      </span>
                      <button
                        type="button"
                        onClick={() => setShowTemplates(false)}
                        className="text-xs text-ink-muted hover:text-ink"
                      >
                        Tutup
                      </button>
                    </div>
                    <div className="grid gap-2 md:grid-cols-2">
                      {Object.entries(SUGGESTIONS).map(([group, items]) => (
                        <div key={group} className="space-y-1">
                          <p className="font-mono text-[10px] uppercase text-ink-muted">{group}</p>
                          {items.map((s) => (
                            <button
                              key={s}
                              type="button"
                              disabled={busy}
                              onClick={() => void ask(s)}
                              className="w-full border border-hairline bg-canvas px-2.5 py-1.5 text-left text-xs text-ink hover:border-navy-teal disabled:opacity-50"
                            >
                              {s}
                            </button>
                          ))}
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                <form
                  onSubmit={(e) => {
                    e.preventDefault();
                    void ask(question);
                  }}
                  className="flex flex-col gap-2.5"
                >
                  <label htmlFor="q" className="sr-only">
                    Pertanyaan
                  </label>
                  <div className="flex flex-col gap-2 sm:flex-row sm:items-end">
                    <textarea
                      id="q"
                      rows={2}
                      maxLength={1000}
                      value={question}
                      onChange={(e) => setQuestionDraft(e.target.value)}
                      onKeyDown={(e) => {
                        if (e.key === "Enter" && !e.shiftKey) {
                          e.preventDefault();
                          void ask(question);
                        }
                      }}
                      className="min-h-[48px] flex-1 resize-y rounded-none border border-input-border bg-canvas px-3 py-2.5 text-sm text-ink placeholder:text-ink-muted focus:border-link"
                      placeholder="Ketik pertanyaan Anda (Enter kirim, Shift+Enter baris baru)..."
                    />
                    <button
                      type="submit"
                      disabled={busy || !question.trim() || !!filterError}
                      className={`${btnPrimary} shrink-0 sm:min-h-[48px]`}
                    >
                      {busy ? <Loader2 aria-hidden className="h-4 w-4 animate-spin" /> : <Send aria-hidden className="h-4 w-4" />}{" "}
                      Kirim
                    </button>
                  </div>

                  <div className="flex flex-wrap items-center gap-x-4 gap-y-2 text-xs text-ink">
                    <button
                      type="button"
                      onClick={() => setShowTemplates((v) => !v)}
                      className="inline-flex min-h-[32px] items-center gap-1.5 border border-hairline bg-surface-warm px-2.5 py-1 text-xs font-medium text-ink hover:border-input-border"
                    >
                      <LayoutList aria-hidden className="h-3.5 w-3.5 text-navy-teal" />
                      Template pertanyaan
                    </button>
                    <label className="flex min-h-[32px] cursor-pointer items-center gap-2">
                      <input
                        type="checkbox"
                        checked={mode === "detailed"}
                        onChange={(e) => setMode(e.target.checked ? "detailed" : "concise")}
                        className="h-4 w-4 rounded-none accent-navy-teal"
                      />
                      Jawaban detail
                    </label>
                    <label className="flex min-h-[32px] cursor-pointer items-center gap-2">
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
              </div>
            )}
          </footer>
        </section>
      </div>
    </>
  );
}
