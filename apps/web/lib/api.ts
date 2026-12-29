import type { ChatEvent } from "./types";

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
  }
}

async function toError(response: Response): Promise<ApiError> {
  const body = (await response.json().catch(() => null)) as { detail?: unknown } | null;
  // FastAPI sends a list for fields that fail validation, and a sentence otherwise.
  const detail = Array.isArray(body?.detail)
    ? body.detail.map((item: { msg: string }) => item.msg).join(". ")
    : body?.detail;
  // A full load, so nothing from the ended session stays in memory.
  // eslint-disable-next-line @next/next/no-location-assign-relative-destination
  if (response.status === 401) window.location.assign("/login");
  return new ApiError(
    typeof detail === "string" ? detail : `The request failed (${response.status}).`,
    response.status,
  );
}

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`/api/backend${path}`, init);
  if (!response.ok) throw await toError(response);
  return response.status === 204 ? (undefined as T) : ((await response.json()) as T);
}

export function postJson<T>(path: string, body?: unknown): Promise<T> {
  return api<T>(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body ?? {}),
  });
}

/** Sends a question and yields the agent's events as they arrive. */
export async function* streamChat(
  question: string,
  conversationId: string | null,
): AsyncGenerator<ChatEvent> {
  const response = await fetch("/api/backend/chat", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question, conversation_id: conversationId }),
  });
  if (!response.ok || !response.body) throw await toError(response);

  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  for (;;) {
    const { done, value } = await reader.read();
    if (done) return;
    buffer += value;
    const events = buffer.split("\n\n");
    buffer = events.pop() ?? "";
    for (const event of events) {
      if (event.startsWith("data: ")) yield JSON.parse(event.slice(6)) as ChatEvent;
    }
  }
}

export const message = (error: unknown) =>
  error instanceof Error ? error.message : "Something went wrong. Try again.";
