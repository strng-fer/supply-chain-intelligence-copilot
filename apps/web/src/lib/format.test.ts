import { describe, expect, it } from "vitest";
import { formatDate, formatIDR, formatKpi, formatNumber, formatPercent, formatValue } from "./format";

const norm = (s: string) => s.replace(/\u00a0/g, " ");

describe("format", () => {
  it("formats IDR with id-ID grouping", () => {
    expect(norm(formatIDR(12500000))).toBe("Rp 12.500.000");
  });
  it("formats percent with a comma decimal", () => {
    expect(formatPercent(26.01)).toBe("26,0%");
  });
  it("formats plain numbers", () => {
    expect(formatNumber(1575)).toBe("1.575");
  });
  it("formats date-only strings without timezone shift", () => {
    expect(formatDate("2026-12-06")).toBe("06 Des 2026");
    expect(formatDate("2026-01-31T23:30:00+07:00")).toBe("31 Jan 2026");
  });
  it("renders missing values as N/A, never 0", () => {
    expect(formatIDR(null)).toBe("N/A");
    expect(formatPercent(undefined)).toBe("N/A");
    expect(formatValue(null, "%")).toBe("N/A");
    expect(formatKpi({ value: 0, unit: "%", status: "na" })).toBe("N/A");
    expect(formatKpi({ value: null, unit: "count", status: "ok" })).toBe("N/A");
  });
  it("keeps a real zero as zero", () => {
    expect(formatKpi({ value: 0, unit: "count", status: "ok" })).toBe("0");
  });
  it("formats days", () => {
    expect(formatValue(3.25, "days")).toBe("3,3 hari");
  });
});
