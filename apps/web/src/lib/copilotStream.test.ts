import { describe, expect, it } from "vitest";
import { parseSse } from "./copilotStream";

describe("parseSse", () => {
  it("parses complete events and keeps the partial remainder", () => {
    const buf = 'event: progress\ndata: {"node":"route","status":"ok"}\n\nevent: result\ndata: {"summary":"x"}\n\nevent: prog';
    const { events, rest } = parseSse(buf);
    expect(events).toEqual([
      { event: "progress", data: { node: "route", status: "ok" } },
      { event: "result", data: { summary: "x" } },
    ]);
    expect(rest).toBe("event: prog");
  });
  it("handles CRLF line endings", () => {
    const { events } = parseSse('event: error\r\ndata: {"error":{"code":"X"}}\r\n\r\n');
    expect(events[0]).toEqual({ event: "error", data: { error: { code: "X" } } });
  });
});
