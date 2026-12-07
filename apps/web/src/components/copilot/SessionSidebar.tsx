"use client";

import clsx from "clsx";
import { Archive, ArchiveRestore, Check, MessageSquarePlus, Pencil, Search, Trash2, X } from "lucide-react";
import { useState } from "react";
import { EmptyState, ErrorState, LoadingSkeleton } from "@/components/ui/basics";
import { btnDark, inputCls } from "@/components/ui/controls";
import type { ApiError, Schemas } from "@/lib/api";
import { formatDateTime } from "@/lib/format";

type SessionItem = Schemas["SessionSummary"];

export interface SessionSidebarProps {
  accountName: string;
  accountRole: string;
  sessions: SessionItem[];
  activeSessionId: string | null;
  tab: "active" | "archived";
  activeCount: number;
  archivedCount: number;
  search: string;
  loading: boolean;
  error: ApiError | Error | null;
  busySessionId: string | null;
  onTabChange: (tab: "active" | "archived") => void;
  onSearchChange: (q: string) => void;
  onRetry: () => void;
  onNewChat: () => void;
  onSelectSession: (id: string) => void;
  onRenameSession: (id: string, title: string) => Promise<void>;
  onToggleArchive: (id: string, archived: boolean) => Promise<void>;
  onDeleteSession: (id: string) => Promise<void>;
}

export function SessionSidebar({
  accountName,
  accountRole,
  sessions,
  activeSessionId,
  tab,
  activeCount,
  archivedCount,
  search,
  loading,
  error,
  busySessionId,
  onTabChange,
  onSearchChange,
  onRetry,
  onNewChat,
  onSelectSession,
  onRenameSession,
  onToggleArchive,
  onDeleteSession,
}: SessionSidebarProps) {
  const [editingId, setEditingId] = useState<string | null>(null);
  const [draftTitle, setDraftTitle] = useState("");
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);

  async function submitRename(id: string) {
    const clean = draftTitle.trim();
    if (!clean) return;
    await onRenameSession(id, clean);
    setEditingId(null);
  }

  return (
    <div className="flex h-full flex-col border border-hairline bg-canvas">
      <div className="border-b border-hairline bg-surface-warm px-3.5 py-3">
        <div className="flex items-center justify-between gap-2">
          <div className="min-w-0">
            <p className="font-mono text-[10px] uppercase tracking-[0.06em] text-eyebrow-red">Arsip Akun</p>
            <p className="truncate text-sm font-medium text-ink">{accountName}</p>
          </div>
          <span className="border border-hairline bg-canvas px-2 py-0.5 font-mono text-[10px] uppercase text-ink-muted">
            {accountRole}
          </span>
        </div>
        <button
          type="button"
          onClick={onNewChat}
          className={`${btnDark} mt-3 w-full`}
        >
          <MessageSquarePlus aria-hidden className="h-4 w-4" />
          Chat baru
        </button>
      </div>

      <div className="border-b border-hairline p-3 space-y-2.5">
        <div className="relative">
          <label htmlFor="session-search" className="sr-only">
            Cari riwayat sesi
          </label>
          <Search aria-hidden className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-ink-muted" />
          <input
            id="session-search"
            type="search"
            value={search}
            onChange={(e) => onSearchChange(e.target.value)}
            placeholder="Cari riwayat chat..."
            className={`${inputCls} w-full pl-8 pr-8 text-xs`}
          />
          {search && (
            <button
              type="button"
              onClick={() => onSearchChange("")}
              aria-label="Hapus pencarian"
              className="absolute right-1.5 top-1/2 inline-flex h-7 w-7 -translate-y-1/2 items-center justify-center text-ink-muted hover:text-ink"
            >
              <X aria-hidden className="h-3.5 w-3.5" />
            </button>
          )}
        </div>

        <div className="grid grid-cols-2 border border-hairline bg-surface-warm" role="tablist" aria-label="Filter arsip sesi">
          <button
            type="button"
            role="tab"
            aria-selected={tab === "active"}
            onClick={() => onTabChange("active")}
            className={clsx(
              "min-h-[38px] px-2 py-1.5 font-mono text-[11px] uppercase tracking-[0.04em] transition-colors",
              tab === "active" ? "bg-navy-deep font-medium text-white" : "text-ink-muted hover:text-ink",
            )}
          >
            Aktif ({activeCount})
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={tab === "archived"}
            onClick={() => onTabChange("archived")}
            className={clsx(
              "min-h-[38px] border-l border-hairline px-2 py-1.5 font-mono text-[11px] uppercase tracking-[0.04em] transition-colors",
              tab === "archived" ? "bg-navy-deep font-medium text-white" : "text-ink-muted hover:text-ink",
            )}
          >
            Arsip ({archivedCount})
          </button>
        </div>
      </div>

      <div className="flex-1 overflow-y-auto p-2.5 space-y-2">
        {loading && <LoadingSkeleton rows={4} label="Memuat riwayat sesi..." />}
        {!loading && error && <ErrorState error={error} onRetry={onRetry} />}
        {!loading && !error && sessions.length === 0 && (
          <EmptyState
            title={
              search
                ? "Tidak ada sesi yang cocok"
                : tab === "archived"
                  ? "Belum ada sesi di arsip"
                  : "Belum ada sesi tersimpan"
            }
            description={
              search
                ? "Coba kata kunci lain atau hapus filter pencarian."
                : tab === "archived"
                  ? "Sesi yang Anda arsipkan akan muncul di sini."
                  : "Mulai chat baru di sebelah kanan untuk menyimpan riwayat analisis Anda."
            }
          />
        )}
        {!loading &&
          !error &&
          sessions.map((s) => {
            const isSelected = s.session_id === activeSessionId;
            const isBusy = busySessionId === s.session_id;
            const isEditing = editingId === s.session_id;
            const isConfirmingDelete = confirmDeleteId === s.session_id;
            const title = (s.title || "").trim() || "Sesi tanpa judul";
            const msgCount = s.message_count ?? 0;

            return (
              <div
                key={s.session_id}
                className={clsx(
                  "border transition-colors",
                  isSelected
                    ? "border-navy-teal border-l-[3px] border-l-primary bg-surface-warm"
                    : "border-hairline bg-canvas hover:border-input-border",
                )}
              >
                {isEditing ? (
                  <form
                    onSubmit={(e) => {
                      e.preventDefault();
                      void submitRename(s.session_id);
                    }}
                    className="p-2.5 space-y-2"
                  >
                    <label htmlFor={`rename-${s.session_id}`} className="sr-only">
                      Judul sesi
                    </label>
                    <input
                      id={`rename-${s.session_id}`}
                      type="text"
                      maxLength={200}
                      autoFocus
                      value={draftTitle}
                      onChange={(e) => setDraftTitle(e.target.value)}
                      onKeyDown={(e) => {
                        if (e.key === "Escape") setEditingId(null);
                      }}
                      className="h-9 w-full rounded-none border border-input-border bg-canvas px-2 text-xs text-ink focus:border-link"
                    />
                    <div className="flex items-center gap-1.5">
                      <button
                        type="submit"
                        disabled={isBusy || !draftTitle.trim()}
                        className="inline-flex min-h-[32px] items-center gap-1 bg-navy-deep px-2.5 text-xs font-medium text-white hover:bg-navy-teal disabled:opacity-50"
                      >
                        <Check aria-hidden className="h-3 w-3" /> Simpan
                      </button>
                      <button
                        type="button"
                        onClick={() => setEditingId(null)}
                        className="inline-flex min-h-[32px] items-center gap-1 border border-input-border bg-canvas px-2.5 text-xs text-ink hover:bg-surface-warm"
                      >
                        Batal
                      </button>
                    </div>
                  </form>
                ) : (
                  <div className="p-2.5">
                    <button
                      type="button"
                      onClick={() => onSelectSession(s.session_id)}
                      className="w-full text-left focus-visible:outline-2"
                    >
                      <div className="flex items-start justify-between gap-2">
                        <p className="line-clamp-2 text-xs font-medium leading-snug text-ink">{title}</p>
                        {s.has_summary && (
                          <span className="shrink-0 border border-[#bdd4ea] bg-surface-ice px-1.5 py-0.5 font-mono text-[10px] text-[#015aa3]">
                            Ringkasan
                          </span>
                        )}
                      </div>
                      {s.last_message_preview && (
                        <p className="mt-1 line-clamp-1 text-[11px] text-ink-muted">{s.last_message_preview}</p>
                      )}
                      <p className="mt-1.5 font-mono text-[10px] text-ink-muted">
                        {msgCount} tanya · {formatDateTime(s.updated_at || s.created_at)}
                      </p>
                    </button>

                    <div className="mt-2 flex flex-wrap items-center gap-1 border-t border-hairline/70 pt-1.5">
                      <button
                        type="button"
                        disabled={isBusy}
                        onClick={() => {
                          setConfirmDeleteId(null);
                          setEditingId(s.session_id);
                          setDraftTitle(title);
                        }}
                        aria-label={`Ubah nama ${title}`}
                        className="inline-flex min-h-[30px] items-center gap-1 px-2 text-[11px] text-ink-muted hover:bg-surface-warm hover:text-ink disabled:opacity-50"
                      >
                        <Pencil aria-hidden className="h-3 w-3" /> Nama
                      </button>
                      <button
                        type="button"
                        disabled={isBusy}
                        onClick={() => void onToggleArchive(s.session_id, !s.is_archived)}
                        aria-label={`${s.is_archived ? "Pulihkan" : "Arsipkan"} ${title}`}
                        className="inline-flex min-h-[30px] items-center gap-1 px-2 text-[11px] text-ink-muted hover:bg-surface-warm hover:text-ink disabled:opacity-50"
                      >
                        {s.is_archived ? (
                          <>
                            <ArchiveRestore aria-hidden className="h-3 w-3" /> Pulihkan
                          </>
                        ) : (
                          <>
                            <Archive aria-hidden className="h-3 w-3" /> Arsipkan
                          </>
                        )}
                      </button>
                      {!isConfirmingDelete ? (
                        <button
                          type="button"
                          disabled={isBusy}
                          onClick={() => setConfirmDeleteId(s.session_id)}
                          aria-label={`Hapus ${title}`}
                          className="ml-auto inline-flex min-h-[30px] items-center gap-1 px-2 text-[11px] text-critical hover:bg-[#fdf2f0] disabled:opacity-50"
                        >
                          <Trash2 aria-hidden className="h-3 w-3" /> Hapus
                        </button>
                      ) : (
                        <div className="ml-auto flex items-center gap-1">
                          <button
                            type="button"
                            disabled={isBusy}
                            onClick={() => {
                              setConfirmDeleteId(null);
                              void onDeleteSession(s.session_id);
                            }}
                            className="inline-flex min-h-[28px] items-center bg-critical-btn px-2 text-[11px] font-medium text-white hover:bg-[#911c13] disabled:opacity-50"
                          >
                            Ya, hapus
                          </button>
                          <button
                            type="button"
                            onClick={() => setConfirmDeleteId(null)}
                            className="inline-flex min-h-[28px] items-center border border-input-border bg-canvas px-2 text-[11px] text-ink hover:bg-surface-warm"
                          >
                            Batal
                          </button>
                        </div>
                      )}
                    </div>
                  </div>
                )}
              </div>
            );
          })}
      </div>
    </div>
  );
}
