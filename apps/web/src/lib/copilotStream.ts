import { ApiError, authHeaders, buildUrl, toApiError, type Schemas } from "./api";
import type { Filters } from "./filters";

export type CopilotAnswer = Schemas["CopilotAnswer"];
export interface ProgressEvent {
  node: string;
  status: string;
  message?: string;
}

export interface SseEvent {
  event: string;
  data: unknown;
}

/** Splits an SSE buffer into complete events; returns the parsed events and the unconsumed remainder. */
export function parseSse(buffer: string): { events: SseEvent[]; rest: string } {
  const events: SseEvent[] = [];
  const normalized = buffer.replace(/\r\n/g, "\n");
  const blocks = normalized.split("\n\n");
  const rest = blocks.pop() ?? "";
  for (const block of blocks) {
    let event = "message";
    const data: string[] = [];
    for (const line of block.split("\n")) {
      if (line.startsWith("event:")) event = line.slice(6).trim();
      else if (line.startsWith("data:")) data.push(line.slice(5).trimStart());
    }
    if (data.length === 0) continue;
    try {
      events.push({ event, data: JSON.parse(data.join("\n")) });
    } catch {
      events.push({ event, data: data.join("\n") });
    }
  }
  return { events, rest };
}

/**
 * POSTs a question with ?stream=true and reads the SSE body with fetch + ReadableStream
 * (EventSource cannot send a POST body or an Authorization header).
 */
export async function askCopilot(
  sessionId: string,
  body: { question: string; filters: Filters; response_mode: "concise" | "detailed" },
  onProgress: (p: ProgressEvent) => void,
  signal?: AbortSignal,
): Promise<CopilotAnswer> {
  const res = await fetch(buildUrl(`/copilot/sessions/${encodeURIComponent(sessionId)}/messages`, { stream: "true" }), {
    method: "POST",
    headers: { ...authHeaders(), "Content-Type": "application/json", Accept: "text/event-stream" },
    body: JSON.stringify(body),
    signal,
  });
  if (!res.ok) throw await toApiError(res);
  if (!res.body) throw new ApiError(0, "STREAM_ERROR", "Respons streaming tidak tersedia.");

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (value) buffer += decoder.decode(value, { stream: true });
    const { events, rest } = parseSse(done ? buffer + "\n\n" : buffer);
    buffer = rest;
    for (const ev of events) {
      if (ev.event === "progress") onProgress(ev.data as ProgressEvent);
      else if (ev.event === "result") return ev.data as CopilotAnswer;
      else if (ev.event === "error") {
        const err = (ev.data as { error?: Record<string, unknown> }).error ?? {};
        throw new ApiError(500, String(err.code ?? "STREAM_ERROR"), String(err.message ?? "Copilot gagal."), err.details ?? null, (err.request_id as string) ?? null);
      }
    }
    if (done) break;
  }
  throw new ApiError(0, "STREAM_ERROR", "Stream berakhir tanpa hasil.");
}
