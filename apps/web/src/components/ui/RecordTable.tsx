import { formatDate, formatNumber } from "@/lib/format";

type Rec = Record<string, unknown>;

function cell(key: string, v: unknown): string {
  if (v === null || v === undefined || v === "") return "-";
  if (typeof v === "number") return formatNumber(v, Number.isInteger(v) ? 0 : 1);
  if (typeof v === "boolean") return v ? "Ya" : "Tidak";
  if (typeof v === "string" && /_date$/.test(key)) return formatDate(v);
  if (Array.isArray(v)) return v.join(", ");
  if (typeof v === "object") return JSON.stringify(v);
  return String(v);
}

/** Small read-only table for loosely typed record lists (report exceptions, audit details). */
export function RecordTable({
  rows,
  columns,
  caption,
}: {
  rows: Rec[] | null | undefined;
  columns?: string[];
  caption: string;
}) {
  const data = rows ?? [];
  if (data.length === 0) return <p className="text-sm text-ink-muted">Tidak ada data.</p>;
  const cols = columns ?? Object.keys(data[0]).slice(0, 8);
  return (
    <div className="overflow-x-auto border border-hairline bg-canvas">
      <table className="w-full border-collapse text-xs">
        <caption className="sr-only">{caption}</caption>
        <thead>
          <tr className="border-b border-hairline bg-surface-warm text-left font-mono text-[11px] uppercase tracking-[0.04em] text-navy-teal">
            {cols.map((c) => (
              <th key={c} scope="col" className="whitespace-nowrap px-2.5 py-2 font-medium">
                {c}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {data.map((r, i) => (
            <tr key={i} className="border-b border-hairline last:border-0 hover:bg-surface-warm/60">
              {cols.map((c) => {
                const isNum = typeof r[c] === "number";
                return (
                  <td key={c} className={`whitespace-nowrap px-2.5 py-2 ${isNum ? "font-mono tabular" : ""}`}>
                    {cell(c, r[c])}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
