import { formatDate, formatNumber } from "@/lib/format";

type Rec = Record<string, unknown>;

function cell(key: string, v: unknown): string {
  if (v === null || v === undefined || v === "") return "—";
  if (typeof v === "number") return formatNumber(v, Number.isInteger(v) ? 0 : 1);
  if (typeof v === "boolean") return v ? "Ya" : "Tidak";
  if (typeof v === "string" && /_date$/.test(key)) return formatDate(v);
  if (Array.isArray(v)) return v.join(", ");
  if (typeof v === "object") return JSON.stringify(v);
  return String(v);
}

/** Small read-only table for loosely typed record lists (report exceptions, audit details). */
export function RecordTable({ rows, columns, caption }: { rows: Rec[] | null | undefined; columns?: string[]; caption: string }) {
  const data = rows ?? [];
  if (data.length === 0) return <p className="text-sm text-muted">Tidak ada data.</p>;
  const cols = columns ?? Object.keys(data[0]).slice(0, 8);
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-xs">
        <caption className="sr-only">{caption}</caption>
        <thead>
          <tr className="border-b border-line text-left text-muted">{cols.map((c) => <th key={c} scope="col" className="whitespace-nowrap px-2 py-1 font-medium">{c}</th>)}</tr>
        </thead>
        <tbody>
          {data.map((r, i) => (
            <tr key={i} className="border-b border-line last:border-0">{cols.map((c) => <td key={c} className="whitespace-nowrap px-2 py-1">{cell(c, r[c])}</td>)}</tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
