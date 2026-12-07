"use client";

import {
  AlertTriangle,
  CheckCircle2,
  Eye,
  EyeOff,
  KeyRound,
  Loader2,
  RefreshCw,
  RotateCcw,
  Server,
  Trash2,
} from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { StatusBadge } from "@/components/ui/badges";
import { Card, ErrorState, LoadingSkeleton } from "@/components/ui/basics";
import { apiFetch, ApiError, type Schemas } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { useApi } from "@/lib/useApi";

type LlmSettings = Schemas["LlmSettingsResponse"];
type ProviderId = Schemas["ActiveLlmConfig"]["provider"];
type ProviderOption = Schemas["ProviderOption"];
type DiscoverResult = Schemas["LlmDiscoverModelsResponse"];
type TestResult = Schemas["LlmTestConnectionResponse"];

const COMPAT_PRESETS: { label: string; baseUrl: string; sampleModel: string }[] = [
  { label: "OpenRouter", baseUrl: "https://openrouter.ai/api/v1", sampleModel: "google/gemini-2.5-flash" },
  { label: "Google Gemini", baseUrl: "https://generativelanguage.googleapis.com/v1beta/openai", sampleModel: "gemini-2.5-flash" },
  { label: "Groq", baseUrl: "https://api.groq.com/openai/v1", sampleModel: "llama-3.3-70b-versatile" },
  { label: "LM Studio (Lokal)", baseUrl: "http://127.0.0.1:1234/v1", sampleModel: "" },
];

const MODEL_PLACEHOLDER: Record<ProviderId, string> = {
  ollama: "Mis. qwen2.5:3b",
  openai: "Mis. gpt-4o-mini",
  anthropic: "Mis. claude-sonnet-4-5",
  deepseek: "Mis. deepseek-chat",
  openai_compat: "Mis. google/gemini-2.5-flash",
};

const inputControlCls =
  "min-h-[44px] w-full rounded-md border border-[#768094] bg-surface px-3 py-2 text-sm text-ink placeholder:text-muted";
const secondaryBtnCls =
  "inline-flex min-h-[44px] items-center justify-center gap-1.5 rounded-md border border-[#768094] bg-surface px-3 py-2 text-sm text-ink hover:bg-bg disabled:cursor-not-allowed disabled:opacity-50";

function keyStatusLabel(p: ProviderOption): string {
  if (!p.requires_api_key) return "Lokal tanpa API key";
  if (p.api_key_source === "saved") return `Key tersimpan (${p.api_key_hint ?? "****"})`;
  if (p.api_key_source === "env") return "Key dari .env server";
  return "Perlu API key";
}

function ModelSettingsEditor({ initial }: { initial: LlmSettings }) {
  const [settings, setSettings] = useState<LlmSettings>(initial);
  const [provider, setProvider] = useState<ProviderId>(initial.active.provider);
  const [model, setModel] = useState<string>(initial.active.model);
  const [baseUrl, setBaseUrl] = useState<string>(initial.active.base_url);
  const [temperature, setTemperature] = useState<string>(String(initial.active.temperature));
  const [apiKey, setApiKey] = useState<string>("");
  const [showKey, setShowKey] = useState<boolean>(false);

  const [saving, setSaving] = useState(false);
  const [testing, setTesting] = useState(false);
  const [resetting, setResetting] = useState(false);
  const [deletingKey, setDeletingKey] = useState(false);
  const [confirmReset, setConfirmReset] = useState(false);
  const [confirmDeleteKey, setConfirmDeleteKey] = useState(false);

  const [formError, setFormError] = useState<string | null>(null);
  const [saveNotice, setSaveNotice] = useState<string | null>(null);
  const [testResult, setTestResult] = useState<TestResult | null>(null);

  const discoverNonce = useRef(0);
  const [discoverReq, setDiscoverReq] = useState<{
    key: string;
    provider: ProviderId;
    baseUrl: string;
    apiKey: string;
  } | null>(() => ({
    key: `${initial.active.provider}|${initial.active.base_url}|0`,
    provider: initial.active.provider,
    baseUrl: initial.active.base_url,
    apiKey: "",
  }));
  const [discoverOutcome, setDiscoverOutcome] = useState<{
    key: string | null;
    data: DiscoverResult | null;
    error: string | null;
  }>({ key: null, data: null, error: null });

  const selectedSpec = settings.providers.find((p) => p.id === provider) ?? settings.providers[0];
  const isActiveProvider = settings.active.provider === provider;
  const deleteKeyBlocked =
    isActiveProvider && selectedSpec.api_key_source === "saved" && settings.env_defaults.provider !== provider;

  const discoverCurrent = discoverReq !== null && discoverOutcome.key === discoverReq.key;
  const discovering = discoverReq !== null && !discoverCurrent;
  const discoverResult = discoverCurrent ? discoverOutcome.data : null;
  const discoverError = discoverCurrent ? discoverOutcome.error : null;

  function loadModels(targetProvider: ProviderId, targetUrl: string, targetKey: string) {
    const nextNonce = ++discoverNonce.current;
    setDiscoverReq({
      key: `${targetProvider}|${targetUrl.trim()}|${nextNonce}`,
      provider: targetProvider,
      baseUrl: targetUrl.trim(),
      apiKey: targetKey.trim(),
    });
  }

  useEffect(() => {
    if (!discoverReq) return;
    const req = discoverReq;
    const ctrl = new AbortController();
    apiFetch<DiscoverResult>("/settings/llm/models", {
      method: "POST",
      signal: ctrl.signal,
      body: {
        provider: req.provider,
        base_url: req.baseUrl || null,
        api_key: req.apiKey || null,
      },
    })
      .then((data) => setDiscoverOutcome({ key: req.key, data, error: null }))
      .catch((e: unknown) => {
        if ((e as Error).name === "AbortError") return;
        setDiscoverOutcome({
          key: req.key,
          data: null,
          error: e instanceof ApiError ? e.message : "Gagal memuat daftar model.",
        });
      });
    return () => ctrl.abort();
  }, [discoverReq]);

  useEffect(() => {
    if (!confirmReset && !confirmDeleteKey) return;
    function onKeyDown(ev: KeyboardEvent) {
      if (ev.key === "Escape") {
        setConfirmReset(false);
        setConfirmDeleteKey(false);
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [confirmReset, confirmDeleteKey]);

  function syncFromSettings(next: LlmSettings) {
    setSettings(next);
    setProvider(next.active.provider);
    setModel(next.active.model);
    setBaseUrl(next.active.base_url);
    setTemperature(String(next.active.temperature));
    setApiKey("");
    setShowKey(false);
    setConfirmReset(false);
    setConfirmDeleteKey(false);
  }

  function handleProviderChange(nextId: ProviderId) {
    if (nextId === provider) return;
    const spec = settings.providers.find((p) => p.id === nextId);
    const nextUrl =
      nextId === settings.active.provider
        ? settings.active.base_url
        : spec?.saved_base_url || spec?.default_base_url || "";
    const nextModel =
      nextId === settings.active.provider
        ? settings.active.model
        : spec?.suggested_models[0] || "";

    setProvider(nextId);
    setBaseUrl(nextUrl);
    setModel(nextModel);
    setApiKey("");
    setShowKey(false);
    setFormError(null);
    setSaveNotice(null);
    setTestResult(null);
    setConfirmDeleteKey(false);

    if (spec && (!spec.requires_api_key || spec.has_api_key)) {
      loadModels(nextId, nextUrl, "");
    } else {
      setDiscoverReq(null);
    }
  }

  function applyPreset(preset: { baseUrl: string; sampleModel: string }) {
    setBaseUrl(preset.baseUrl);
    if (preset.sampleModel) setModel(preset.sampleModel);
    setFormError(null);
    setTestResult(null);
    if (apiKey.trim() || selectedSpec.has_api_key) {
      loadModels(provider, preset.baseUrl, apiKey);
    }
  }

  async function handleSave(e: React.FormEvent) {
    e.preventDefault();
    const trimmedModel = model.trim();
    const parsedTemp = Number(temperature);
    if (!trimmedModel) {
      setFormError("ID model wajib diisi.");
      return;
    }
    if (Number.isNaN(parsedTemp) || parsedTemp < 0 || parsedTemp > 2) {
      setFormError("Temperature harus bernilai antara 0.0 dan 2.0.");
      return;
    }

    setSaving(true);
    setFormError(null);
    setSaveNotice(null);
    try {
      const updated = await apiFetch<LlmSettings>("/settings/llm", {
        method: "PUT",
        body: {
          provider,
          model: trimmedModel,
          base_url: baseUrl.trim() || null,
          temperature: parsedTemp,
          api_key: apiKey.trim() || null,
          clear_api_key: false,
        },
      });
      syncFromSettings(updated);
      setSaveNotice(`Pengaturan model disimpan: ${updated.active.provider_label} (${updated.active.model}).`);
      loadModels(updated.active.provider, updated.active.base_url, "");
    } catch (err) {
      setFormError(err instanceof ApiError ? err.message : "Gagal menyimpan pengaturan model.");
    } finally {
      setSaving(false);
    }
  }

  async function handleTestConnection() {
    const trimmedModel = model.trim();
    if (!trimmedModel) {
      setFormError("Masukkan ID model terlebih dahulu sebelum menguji koneksi.");
      return;
    }
    setTesting(true);
    setFormError(null);
    setTestResult(null);
    try {
      const res = await apiFetch<TestResult>("/settings/llm/test", {
        method: "POST",
        body: {
          provider,
          model: trimmedModel,
          base_url: baseUrl.trim() || null,
          api_key: apiKey.trim() || null,
        },
      });
      setTestResult(res);
    } catch (err) {
      setFormError(err instanceof ApiError ? err.message : "Gagal menguji koneksi provider.");
    } finally {
      setTesting(false);
    }
  }

  async function handleResetToEnv() {
    setResetting(true);
    setFormError(null);
    setSaveNotice(null);
    setTestResult(null);
    try {
      const updated = await apiFetch<LlmSettings>("/settings/llm/reset", { method: "POST" });
      syncFromSettings(updated);
      setSaveNotice(`Pengaturan dikembalikan ke default .env (${updated.active.provider_label}, ${updated.active.model}).`);
      loadModels(updated.active.provider, updated.active.base_url, "");
    } catch (err) {
      setFormError(err instanceof ApiError ? err.message : "Gagal mereset pengaturan model.");
    } finally {
      setResetting(false);
    }
  }

  async function handleDeleteKey() {
    setDeletingKey(true);
    setFormError(null);
    setSaveNotice(null);
    try {
      const updated = await apiFetch<LlmSettings>(`/settings/llm/providers/${provider}/key`, { method: "DELETE" });
      setSettings(updated);
      setApiKey("");
      setConfirmDeleteKey(false);
      setSaveNotice(`API key tersimpan untuk ${selectedSpec.label} telah dihapus.`);
    } catch (err) {
      setFormError(err instanceof ApiError ? err.message : "Gagal menghapus API key.");
      setConfirmDeleteKey(false);
    } finally {
      setDeletingKey(false);
    }
  }

  const busy = saving || testing || resetting || deletingKey;

  return (
    <div className="space-y-4">
      <Card
        title="Model AI aktif saat ini"
        actions={
          settings.active.source === "database" && !confirmReset ? (
            <button
              type="button"
              onClick={() => setConfirmReset(true)}
              disabled={busy}
              className={secondaryBtnCls}
            >
              <RotateCcw aria-hidden className="h-4 w-4" />
              Reset ke default (.env)
            </button>
          ) : null
        }
      >
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="space-y-1">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-base font-semibold text-ink">{settings.active.model}</span>
              <StatusBadge tone={settings.active.configured ? "ok" : "warning"}>
                {settings.active.configured ? "Siap digunakan" : "Belum siap"}
              </StatusBadge>
            </div>
            <p className="text-xs text-muted">
              Provider: <span className="font-medium text-ink">{settings.active.provider_label}</span> · Host:{" "}
              <span className="font-medium text-ink">{settings.active.base_url_host ?? settings.active.base_url}</span> ·
              Sumber:{" "}
              <span className="font-medium text-ink">
                {settings.active.source === "database" ? "Pengaturan aplikasi" : "Default .env"}
              </span>
              {settings.active.source === "database" && settings.active.updated_at && (
                <>
                  {" "}
                  · Diperbarui {formatDateTime(settings.active.updated_at)}
                  {settings.active.updated_by ? ` oleh ${settings.active.updated_by}` : ""}
                </>
              )}
            </p>
          </div>
          {confirmReset && (
            <div role="region" aria-label="Konfirmasi reset pengaturan" className="flex flex-wrap items-center gap-2 rounded-md border border-[#B7791F]/40 bg-[#FAF4EA] px-3 py-2 text-xs text-[#8A5812]">
              <span>Kembalikan ke default .env ({settings.env_defaults.provider} / {settings.env_defaults.model})?</span>
              <button
                type="button"
                onClick={() => void handleResetToEnv()}
                disabled={resetting}
                className="min-h-[44px] rounded-md bg-critical px-3 py-1.5 text-xs font-medium text-white disabled:opacity-50"
              >
                {resetting ? "Mereset..." : "Ya, reset"}
              </button>
              <button
                type="button"
                onClick={() => setConfirmReset(false)}
                disabled={resetting}
                className="min-h-[44px] rounded-md border border-[#768094] bg-surface px-3 py-1.5 text-xs text-ink"
              >
                Batal
              </button>
            </div>
          )}
        </div>
      </Card>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        <Card className="lg:col-span-7" title="Konfigurasi provider dan model">
          <form onSubmit={(e) => void handleSave(e)} className="space-y-4">
            <fieldset>
              <legend className="mb-2 text-xs font-semibold text-ink">Pilih provider LLM</legend>
              <div role="radiogroup" aria-label="Pilih provider LLM" className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                {settings.providers.map((p) => {
                  const selected = p.id === provider;
                  return (
                    <button
                      key={p.id}
                      type="button"
                      role="radio"
                      aria-checked={selected}
                      onClick={() => handleProviderChange(p.id)}
                      className={`flex min-h-[52px] flex-col items-start justify-center rounded-md border px-3 py-2 text-left transition-colors ${
                        selected
                          ? "border-2 border-accent bg-accent/5 text-ink"
                          : "border-[#768094] bg-surface text-ink hover:bg-bg"
                      }`}
                    >
                      <span className="flex w-full items-center justify-between gap-2 text-sm font-medium">
                        <span>{p.label}</span>
                        {selected && (
                          <span className="rounded bg-accent px-1.5 py-0.5 text-[11px] font-medium text-white">
                            Dipilih
                          </span>
                        )}
                      </span>
                      <span className="mt-0.5 text-xs text-muted">{keyStatusLabel(p)}</span>
                    </button>
                  );
                })}
              </div>
            </fieldset>

            {provider === "openai_compat" && (
              <div>
                <p className="mb-1.5 text-xs font-medium text-muted">Preset endpoint OpenAI-Compatible</p>
                <div className="flex flex-wrap gap-2">
                  {COMPAT_PRESETS.map((preset) => (
                    <button
                      key={preset.label}
                      type="button"
                      onClick={() => applyPreset(preset)}
                      className={secondaryBtnCls}
                    >
                      {preset.label}
                    </button>
                  ))}
                </div>
              </div>
            )}

            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <label className="flex flex-col gap-1 text-xs font-medium text-ink" htmlFor="llm-model">
                ID model chat
                <input
                  id="llm-model"
                  type="text"
                  required
                  maxLength={200}
                  value={model}
                  onChange={(e) => setModel(e.target.value)}
                  placeholder={MODEL_PLACEHOLDER[provider]}
                  className={inputControlCls}
                />
              </label>

              <label className="flex flex-col gap-1 text-xs font-medium text-ink" htmlFor="llm-temperature">
                Temperature (0.0 sampai 2.0)
                <input
                  id="llm-temperature"
                  type="number"
                  min={0}
                  max={2}
                  step={0.1}
                  required
                  value={temperature}
                  onChange={(e) => setTemperature(e.target.value)}
                  className={inputControlCls}
                />
              </label>
            </div>

            <div>
              <label className="flex flex-col gap-1 text-xs font-medium text-ink" htmlFor="llm-base-url">
                Base URL endpoint
                <input
                  id="llm-base-url"
                  type="url"
                  required
                  maxLength={500}
                  value={baseUrl}
                  onChange={(e) => setBaseUrl(e.target.value)}
                  placeholder={selectedSpec.default_base_url}
                  className={inputControlCls}
                />
              </label>
              <p className="mt-1 text-xs text-muted">
                Endpoint cloud eksternal wajib menggunakan HTTPS. Nilai default: {selectedSpec.default_base_url}
              </p>
            </div>

            {selectedSpec.requires_api_key && (
              <div className="space-y-2 rounded-md border border-line bg-bg/60 p-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="inline-flex items-center gap-1.5 text-xs font-medium text-ink">
                    <KeyRound aria-hidden className="h-3.5 w-3.5" />
                    API Key ({selectedSpec.label})
                  </span>
                  <span className="text-xs text-muted">{keyStatusLabel(selectedSpec)}</span>
                </div>

                <div className="flex flex-col gap-2 sm:flex-row">
                  <div className="flex-1">
                    <label className="sr-only" htmlFor="llm-api-key">
                      API Key untuk {selectedSpec.label}
                    </label>
                    <input
                      id="llm-api-key"
                      type={showKey ? "text" : "password"}
                      autoComplete="new-password"
                      spellCheck={false}
                      maxLength={500}
                      value={apiKey}
                      onChange={(e) => setApiKey(e.target.value)}
                      placeholder={
                        selectedSpec.has_api_key
                          ? "Kosongkan untuk mempertahankan key tersimpan"
                          : "Tempel API key provider Anda"
                      }
                      className={inputControlCls}
                    />
                  </div>
                  <button
                    type="button"
                    onClick={() => setShowKey((s) => !s)}
                    className={secondaryBtnCls}
                    aria-label={showKey ? "Sembunyikan API key" : "Tampilkan API key"}
                  >
                    {showKey ? <EyeOff aria-hidden className="h-4 w-4" /> : <Eye aria-hidden className="h-4 w-4" />}
                    {showKey ? "Sembunyikan" : "Tampilkan"}
                  </button>
                </div>

                {selectedSpec.api_key_source === "saved" && !confirmDeleteKey && (
                  <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                    <button
                      type="button"
                      disabled={busy || deleteKeyBlocked}
                      onClick={() => setConfirmDeleteKey(true)}
                      className="inline-flex min-h-[44px] items-center gap-1.5 rounded-md border border-[#C43131]/50 bg-surface px-3 py-1.5 text-xs font-medium text-[#A62626] hover:bg-[#FCF5F5] disabled:cursor-not-allowed disabled:opacity-50"
                    >
                      <Trash2 aria-hidden className="h-3.5 w-3.5" />
                      Hapus API key tersimpan
                    </button>
                    {deleteKeyBlocked && (
                      <span className="text-xs text-muted">
                        Pindah ke provider lain atau isi API key baru sebelum menghapus key aktif ini.
                      </span>
                    )}
                  </div>
                )}

                {confirmDeleteKey && (
                  <div className="flex flex-wrap items-center gap-2 rounded-md border border-[#C43131]/40 bg-[#FCF5F5] p-2 text-xs text-[#A62626]">
                    <span>Hapus API key tersimpan untuk {selectedSpec.label}?</span>
                    <button
                      type="button"
                      disabled={deletingKey}
                      onClick={() => void handleDeleteKey()}
                      className="min-h-[44px] rounded-md bg-critical px-3 py-1.5 text-xs font-medium text-white disabled:opacity-50"
                    >
                      {deletingKey ? "Menghapus..." : "Ya, hapus key"}
                    </button>
                    <button
                      type="button"
                      disabled={deletingKey}
                      onClick={() => setConfirmDeleteKey(false)}
                      className="min-h-[44px] rounded-md border border-[#768094] bg-surface px-3 py-1.5 text-xs text-ink"
                    >
                      Batal
                    </button>
                  </div>
                )}
              </div>
            )}

            <div className="flex flex-wrap gap-2 pt-1">
              <button
                type="submit"
                disabled={busy}
                className="inline-flex min-h-[44px] items-center justify-center gap-1.5 rounded-md bg-accent px-4 py-2 text-sm font-medium text-white disabled:opacity-60"
              >
                {saving && <Loader2 aria-hidden className="h-4 w-4 animate-spin" />}
                {saving ? "Menyimpan..." : "Simpan pengaturan model"}
              </button>
              <button
                type="button"
                disabled={busy}
                onClick={() => void handleTestConnection()}
                className={secondaryBtnCls}
              >
                {testing ? <Loader2 aria-hidden className="h-4 w-4 animate-spin" /> : <Server aria-hidden className="h-4 w-4" />}
                {testing ? "Menguji..." : "Uji koneksi"}
              </button>
            </div>

            <div aria-live="polite" className="space-y-2">
              {formError && (
                <p
                  role="alert"
                  className="flex items-start gap-2 rounded-md border border-[#C43131]/40 bg-[#FCF5F5] p-3 text-xs text-[#A62626]"
                >
                  <AlertTriangle aria-hidden className="mt-0.5 h-4 w-4 shrink-0" />
                  <span>{formError}</span>
                </p>
              )}
              {saveNotice && (
                <p
                  role="status"
                  className="flex items-start gap-2 rounded-md border border-[#18845B]/40 bg-[#E8F3EE] p-3 text-xs text-[#146C4A]"
                >
                  <CheckCircle2 aria-hidden className="mt-0.5 h-4 w-4 shrink-0" />
                  <span>{saveNotice}</span>
                </p>
              )}
              {testResult && (
                <p
                  role="status"
                  className={`flex items-start gap-2 rounded-md border p-3 text-xs ${
                    !testResult.ok
                      ? "border-[#C43131]/40 bg-[#FCF5F5] text-[#A62626]"
                      : testResult.status === "connected_model_unverified"
                        ? "border-[#B7791F]/40 bg-[#FAF4EA] text-[#8A5812]"
                        : "border-[#18845B]/40 bg-[#E8F3EE] text-[#146C4A]"
                  }`}
                >
                  {testResult.ok && testResult.status !== "connected_model_unverified" ? (
                    <CheckCircle2 aria-hidden className="mt-0.5 h-4 w-4 shrink-0" />
                  ) : (
                    <AlertTriangle aria-hidden className="mt-0.5 h-4 w-4 shrink-0" />
                  )}
                  <span>
                    {testResult.message}
                    {testResult.latency_ms ? ` (${testResult.latency_ms} ms)` : ""}
                  </span>
                </p>
              )}
            </div>
          </form>
        </Card>

        <div className="space-y-4 lg:col-span-5">
          <Card
            title="Model tersedia"
            actions={
              <button
                type="button"
                disabled={discovering}
                onClick={() => loadModels(provider, baseUrl, apiKey)}
                className={secondaryBtnCls}
              >
                {discovering ? (
                  <Loader2 aria-hidden className="h-4 w-4 animate-spin" />
                ) : (
                  <RefreshCw aria-hidden className="h-4 w-4" />
                )}
                Muat daftar model
              </button>
            }
          >
            {discovering && (
              <div className="space-y-2 py-2">
                <LoadingSkeleton rows={3} />
                <p className="text-xs text-muted">Mengambil daftar model dari {selectedSpec.label}...</p>
              </div>
            )}

            {!discovering && discoverError && (
              <div className="space-y-2 rounded-md border border-[#C43131]/40 bg-[#FCF5F5] p-3 text-xs text-[#A62626]">
                <p className="flex items-center gap-1.5 font-medium">
                  <AlertTriangle aria-hidden className="h-4 w-4" />
                  {discoverError}
                </p>
                <button
                  type="button"
                  onClick={() => loadModels(provider, baseUrl, apiKey)}
                  className={secondaryBtnCls}
                >
                  Muat ulang
                </button>
              </div>
            )}

            {!discovering && !discoverError && discoverResult && !discoverResult.reachable && (
              <p className="rounded-md border border-line bg-bg p-3 text-xs text-muted">
                {discoverResult.error ?? "Daftar model live belum dapat dimuat."} Anda tetap dapat memilih model rekomendasi di bawah atau mengetik ID model secara manual.
              </p>
            )}

            {!discovering && !discoverError && discoverResult?.reachable && discoverResult.models.length === 0 && (
              <p className="rounded-md border border-line bg-bg p-3 text-xs text-muted">
                Server terhubung, tetapi tidak ada model chat yang tercantum. Anda dapat mengetik ID model secara manual atau memilih rekomendasi di bawah.
              </p>
            )}

            {!discovering && discoverResult && discoverResult.models.length > 0 && (
              <div className="mt-2 space-y-1.5">
                <p className="text-xs font-medium text-muted">
                  Dari endpoint ({discoverResult.models.length} model chat)
                </p>
                <div className="max-h-64 space-y-1.5 overflow-y-auto pr-1">
                  {discoverResult.models.map((m) => {
                    const selected = model.trim() === m.id;
                    return (
                      <button
                        key={m.id}
                        type="button"
                        onClick={() => setModel(m.id)}
                        className={`flex min-h-[44px] w-full items-center justify-between gap-2 rounded-md border px-3 py-2 text-left text-xs ${
                          selected
                            ? "border-2 border-accent bg-accent/5 text-ink"
                            : "border-[#768094] bg-surface text-ink hover:bg-bg"
                        }`}
                      >
                        <span className="min-w-0">
                          <span className="block truncate font-medium">{m.id}</span>
                          {(m.parameter_size || m.family) && (
                            <span className="block text-[11px] text-muted">
                              {[m.family, m.parameter_size].filter(Boolean).join(" · ")}
                            </span>
                          )}
                        </span>
                        {selected && (
                          <span className="shrink-0 rounded bg-accent px-1.5 py-0.5 text-[11px] font-medium text-white">
                            Dipilih
                          </span>
                        )}
                      </button>
                    );
                  })}
                </div>
              </div>
            )}

            <div className="mt-4 border-t border-line pt-3">
              <p className="mb-2 text-xs font-medium text-muted">Model rekomendasi ({selectedSpec.label})</p>
              <div className="flex flex-wrap gap-2">
                {selectedSpec.suggested_models.map((sm) => {
                  const selected = model.trim() === sm;
                  return (
                    <button
                      key={sm}
                      type="button"
                      onClick={() => setModel(sm)}
                      className={`min-h-[44px] rounded-md border px-3 py-1.5 text-xs ${
                        selected
                          ? "border-2 border-accent bg-accent text-white font-medium"
                          : "border-[#768094] bg-surface text-ink hover:bg-bg"
                      }`}
                    >
                      {sm}
                    </button>
                  );
                })}
              </div>
            </div>
          </Card>

          <Card title="Keamanan dan embedding">
            <ul className="space-y-2 text-xs text-muted">
              <li>
                API key disimpan dalam bentuk terenkripsi di server dan tidak pernah dikembalikan ke browser maupun dicatat ke audit log.
              </li>
              <li>
                Setiap penyimpanan, reset, penghapusan key, dan uji koneksi tercatat di Audit log.
              </li>
              <li>
                Model embedding tetap mengikuti konfigurasi server:{" "}
                <span className="font-medium text-ink">
                  {settings.embedding.configured
                    ? `${settings.embedding.provider} · ${settings.embedding.model} (${settings.embedding.dimension} dimensi)`
                    : "Belum dikonfigurasi (pencarian leksikal)"}
                </span>
                .
              </li>
            </ul>
          </Card>
        </div>
      </div>
    </div>
  );
}

export function ModelSettingsPanel() {
  const q = useApi<LlmSettings>("/settings/llm");
  if (q.error) return <ErrorState error={q.error} onRetry={q.reload} />;
  if (q.loading || !q.data) {
    return (
      <Card title="Pengaturan Model AI">
        <p className="mb-3 text-xs text-muted">Memuat pengaturan model AI...</p>
        <LoadingSkeleton rows={5} />
      </Card>
    );
  }
  return <ModelSettingsEditor initial={q.data} />;
}
