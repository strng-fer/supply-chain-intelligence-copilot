"use client";

export const inputCls =
  "h-11 rounded-none border border-input-border bg-canvas px-3 text-sm text-ink placeholder:text-ink-muted focus:border-link sm:h-10";

export const btnPrimary =
  "inline-flex min-h-[44px] items-center justify-center gap-2 rounded-none bg-primary px-5 py-2 text-sm font-medium text-white transition-colors hover:bg-primary-hover disabled:cursor-not-allowed disabled:opacity-50 sm:min-h-[40px]";

export const btnDark =
  "inline-flex min-h-[44px] items-center justify-center gap-2 rounded-none bg-ink px-5 py-2 text-sm font-medium text-white transition-colors hover:bg-navy-teal disabled:cursor-not-allowed disabled:opacity-50 sm:min-h-[40px]";

export const btnOutline =
  "inline-flex min-h-[44px] items-center justify-center gap-2 rounded-none border border-input-border bg-canvas px-4 py-2 text-sm font-medium text-ink transition-colors hover:bg-surface-warm disabled:cursor-not-allowed disabled:opacity-50 sm:min-h-[40px]";

export const btnSuccess =
  "inline-flex min-h-[44px] items-center justify-center gap-2 rounded-none bg-success-btn px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-[#00593c] disabled:cursor-not-allowed disabled:opacity-50 sm:min-h-[40px]";

export const btnCritical =
  "inline-flex min-h-[44px] items-center justify-center gap-2 rounded-none bg-critical-btn px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-[#911c13] disabled:cursor-not-allowed disabled:opacity-50 sm:min-h-[40px]";

export function SelectField({
  label,
  value,
  onChange,
  options,
  allLabel = "Semua",
}: {
  label: string;
  value: string | undefined;
  onChange: (v: string | null) => void;
  options: { value: string; label: string }[];
  allLabel?: string;
}) {
  return (
    <label className="flex flex-col gap-1 font-mono text-[11px] uppercase tracking-[0.04em] text-navy-teal">
      {label}
      <select className={inputCls} value={value ?? ""} onChange={(e) => onChange(e.target.value || null)}>
        <option value="">{allLabel}</option>
        {options.map((o) => (
          <option key={o.value} value={o.value}>
            {o.label}
          </option>
        ))}
      </select>
    </label>
  );
}

export function CheckboxField({
  label,
  checked,
  onChange,
}: {
  label: string;
  checked: boolean;
  onChange: (v: boolean) => void;
}) {
  return (
    <label className="flex min-h-[44px] cursor-pointer items-center gap-2 self-end text-sm text-ink sm:min-h-[40px]">
      <input
        type="checkbox"
        checked={checked}
        onChange={(e) => onChange(e.target.checked)}
        className="h-4 w-4 rounded-none accent-navy-teal"
      />
      {label}
    </label>
  );
}

export function KpiGrid({ children }: { children: React.ReactNode }) {
  return <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6">{children}</div>;
}
