"use client";

import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { formatDate, formatValue } from "@/lib/format";
import { Card, EmptyState } from "./basics";

export interface Series {
  key: string;
  label: string;
  color: string;
  unit?: string;
}

type Row = Record<string, unknown>;

const AXIS_TICK = {
  fontSize: 11,
  fill: "#5a6f77",
  fontFamily: "var(--font-dm-mono), monospace",
};

const TOOLTIP_STYLE = {
  backgroundColor: "#ffffff",
  border: "1px solid #dce0e2",
  borderRadius: 0,
  boxShadow: "0 4px 15px rgba(27,49,57,0.13)",
  fontSize: 12,
  color: "#1b3139",
};

const TOOLTIP_LABEL_STYLE = {
  fontFamily: "var(--font-dm-mono), monospace",
  color: "#5a6f77",
  marginBottom: 4,
};

/** Screen-reader table so every chart has a textual equivalent. */
function SrTable({ rows, xKey, series, xLabel }: { rows: Row[]; xKey: string; series: Series[]; xLabel: string }) {
  return (
    <table className="sr-only">
      <thead>
        <tr>
          <th>{xLabel}</th>
          {series.map((s) => (
            <th key={s.key}>{s.label}</th>
          ))}
        </tr>
      </thead>
      <tbody>
        {rows.map((r, i) => (
          <tr key={i}>
            <td>{String(r[xKey])}</td>
            {series.map((s) => (
              <td key={s.key}>{formatValue(r[s.key] as number | null, s.unit)}</td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  );
}

interface ChartProps {
  title: string;
  eyebrow?: string;
  rows: Row[] | null | undefined;
  xKey: string;
  xLabel?: string;
  series: Series[];
  summary?: string;
  height?: number;
  xIsDate?: boolean;
}

export function TrendChart({
  title,
  eyebrow,
  rows,
  xKey,
  xLabel = "Tanggal",
  series,
  summary,
  height = 220,
  xIsDate = true,
}: ChartProps) {
  const data = rows ?? [];
  return (
    <Card title={title} eyebrow={eyebrow}>
      {data.length === 0 ? (
        <EmptyState title="Tidak ada data untuk grafik ini." />
      ) : (
        <div role="img" aria-label={summary ?? title}>
          <ResponsiveContainer width="100%" height={height}>
            <LineChart data={data} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
              <CartesianGrid stroke="#dce0e2" strokeDasharray="0" vertical={false} />
              <XAxis
                dataKey={xKey}
                tick={AXIS_TICK}
                axisLine={{ stroke: "#dce0e2" }}
                tickLine={false}
                tickFormatter={(v) => (xIsDate ? formatDate(String(v)).slice(0, 6) : String(v))}
              />
              <YAxis tick={AXIS_TICK} axisLine={{ stroke: "#dce0e2" }} tickLine={false} width={44} />
              <Tooltip
                contentStyle={TOOLTIP_STYLE}
                labelStyle={TOOLTIP_LABEL_STYLE}
                formatter={(v, _n, item) =>
                  formatValue(v as number, series.find((s) => s.key === item.dataKey)?.unit)
                }
                labelFormatter={(l) => (xIsDate ? formatDate(String(l)) : String(l))}
              />
              <Legend wrapperStyle={{ fontSize: 12, fontFamily: "var(--font-dm-sans), sans-serif" }} />
              {series.map((s) => (
                <Line
                  key={s.key}
                  type="monotone"
                  dataKey={s.key}
                  name={s.label}
                  stroke={s.color}
                  strokeWidth={2.25}
                  dot={false}
                  connectNulls={false}
                />
              ))}
            </LineChart>
          </ResponsiveContainer>
        </div>
      )}
      {summary && <p className="mt-2.5 text-xs text-ink-muted">{summary}</p>}
      <SrTable rows={data} xKey={xKey} series={series} xLabel={xLabel} />
    </Card>
  );
}

export function BreakdownBarChart({
  title,
  eyebrow,
  rows,
  xKey,
  xLabel = "Kategori",
  series,
  summary,
  height = 220,
}: ChartProps) {
  const data = rows ?? [];
  return (
    <Card title={title} eyebrow={eyebrow}>
      {data.length === 0 ? (
        <EmptyState title="Tidak ada data untuk grafik ini." />
      ) : (
        <div role="img" aria-label={summary ?? title}>
          <ResponsiveContainer width="100%" height={height}>
            <BarChart data={data} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
              <CartesianGrid stroke="#dce0e2" strokeDasharray="0" vertical={false} />
              <XAxis
                dataKey={xKey}
                tick={AXIS_TICK}
                axisLine={{ stroke: "#dce0e2" }}
                tickLine={false}
                interval={0}
                angle={data.length > 6 ? -25 : 0}
                textAnchor={data.length > 6 ? "end" : "middle"}
                height={data.length > 6 ? 60 : 30}
              />
              <YAxis tick={AXIS_TICK} axisLine={{ stroke: "#dce0e2" }} tickLine={false} width={48} />
              <Tooltip
                contentStyle={TOOLTIP_STYLE}
                labelStyle={TOOLTIP_LABEL_STYLE}
                formatter={(v, _n, item) =>
                  formatValue(v as number, series.find((s) => s.key === item.dataKey)?.unit)
                }
              />
              {series.length > 1 && (
                <Legend wrapperStyle={{ fontSize: 12, fontFamily: "var(--font-dm-sans), sans-serif" }} />
              )}
              {series.map((s) => (
                <Bar key={s.key} dataKey={s.key} name={s.label} fill={s.color} radius={[0, 0, 0, 0]} />
              ))}
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}
      {summary && <p className="mt-2.5 text-xs text-ink-muted">{summary}</p>}
      <SrTable rows={data} xKey={xKey} series={series} xLabel={xLabel} />
    </Card>
  );
}
