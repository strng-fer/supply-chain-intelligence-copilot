import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError, apiFetchBlob, parseContentDispositionFilename } from "./api";

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("parseContentDispositionFilename", () => {
  it("extracts quoted and unquoted filenames", () => {
    expect(parseContentDispositionFilename('attachment; filename="weekly-report-2026-12-06.pdf"')).toBe(
      "weekly-report-2026-12-06.pdf",
    );
    expect(parseContentDispositionFilename("attachment; filename=report.csv")).toBe("report.csv");
  });

  it("extracts RFC 5987 UTF-8 filenames and strips path separators", () => {
    expect(parseContentDispositionFilename("attachment; filename*=UTF-8''laporan%20mingguan.pdf")).toBe(
      "laporan mingguan.pdf",
    );
    expect(parseContentDispositionFilename('attachment; filename="../../etc/evil.pdf"')).toBe("evil.pdf");
    expect(parseContentDispositionFilename("attachment; filename=C:\\temp\\safe.pdf")).toBe("safe.pdf");
  });

  it("returns null when header or filename is missing", () => {
    expect(parseContentDispositionFilename(null)).toBeNull();
    expect(parseContentDispositionFilename("attachment")).toBeNull();
  });
});

describe("apiFetchBlob", () => {
  it("returns blob, parsed filename, and response headers", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response("%PDF-1.4\n", {
        status: 200,
        headers: {
          "Content-Type": "application/pdf",
          "Content-Disposition": 'attachment; filename="weekly-report.pdf"',
          "X-Report-Id": "12345678-1234-1234-1234-1234567890ab",
        },
      }),
    );
    vi.stubGlobal("fetch", fetchMock);

    const res = await apiFetchBlob("/reports/weekly/pdf", { method: "POST", body: { compare: true } });
    expect(res.filename).toBe("weekly-report.pdf");
    expect(res.headers.get("x-report-id")).toBe("12345678-1234-1234-1234-1234567890ab");
    expect(await res.blob.text()).toBe("%PDF-1.4\n");
  });

  it("throws ApiError on non-2xx responses", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ error: { code: "VALIDATION_ERROR", message: "Filter tidak valid" } }), {
        status: 422,
        headers: { "Content-Type": "application/json" },
      }),
    );
    vi.stubGlobal("fetch", fetchMock);

    await expect(apiFetchBlob("/reports/weekly/pdf", { method: "POST", body: {} })).rejects.toMatchObject({
      name: "Error",
      status: 422,
      code: "VALIDATION_ERROR",
      message: "Filter tidak valid",
    });
    await expect(apiFetchBlob("/reports/weekly/pdf", { method: "POST", body: {} })).rejects.toBeInstanceOf(ApiError);
  });
});
