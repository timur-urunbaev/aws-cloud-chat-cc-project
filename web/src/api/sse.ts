/** The events of specs/001-chat-core/contracts/sse-events.md that this site uses. */
export type BusyState = "thinking" | "calling_tool" | "waiting_confirmation" | "writing";
export type ChatEvent =
  | { event: "message_start"; data: { message_id: string } }
  | { event: "status"; data: { state: BusyState } }
  | { event: "delta"; data: { text: string } }
  | { event: "tool_call"; data: { tool_call_id: string; service: string; tool: string } }
  | { event: "tool_result"; data: { tool_call_id: string; ok: boolean } }
  | { event: "error"; data: { code: string; message_localized: string; retryable: boolean } }
  | { event: "done"; data: { message_id: string; status: "complete" | "interrupted" } };

/** The server sends at least a `: ping` every 15 s. Longer silence means a dead connection. */
export const SILENCE_MS = 40_000;

async function readInTime(
  reader: ReadableStreamDefaultReader<Uint8Array>,
  ms: number,
): Promise<ReadableStreamReadResult<Uint8Array>> {
  let timer: ReturnType<typeof setTimeout> | undefined;
  const silence = new Promise<never>((_, reject) => {
    timer = setTimeout(() => reject(new Error("silence")), ms);
  });
  try {
    return await Promise.race([reader.read(), silence]);
  } finally {
    clearTimeout(timer);
  }
}

/** Parses server-sent events. Heartbeats and unfinished events are skipped. */
export async function* readEvents(
  body: ReadableStream<Uint8Array>,
  silenceMs = SILENCE_MS,
): AsyncGenerator<ChatEvent> {
  const reader = body.getReader();
  const decoder = new TextDecoder();
  let rest = "";
  let event = "";
  let data: string[] = [];
  try {
    for (;;) {
      const { done, value } = await readInTime(reader, silenceMs);
      if (done) return;
      const lines = (rest + decoder.decode(value, { stream: true })).split("\n");
      rest = lines.pop() ?? "";
      for (const raw of lines) {
        const line = raw.replace(/\r$/, "");
        if (line === "") {
          if (event && data.length)
            yield { event, data: JSON.parse(data.join("\n")) as unknown } as ChatEvent;
          event = "";
          data = [];
        } else if (line.startsWith("event:")) {
          event = line.slice(6).trim();
        } else if (line.startsWith("data:")) {
          data.push(line.slice(5).replace(/^ /, ""));
        }
      }
    }
  } finally {
    void reader.cancel().catch(() => undefined);
  }
}
