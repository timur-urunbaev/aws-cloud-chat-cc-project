import { describe, expect, test, vi } from "vitest";
import { readEvents } from "../../src/api/sse";

const encoder = new TextEncoder();

function streamOf(...chunks: (string | Uint8Array)[]): ReadableStream<Uint8Array> {
  return new ReadableStream({
    start(controller) {
      for (const chunk of chunks)
        controller.enqueue(typeof chunk === "string" ? encoder.encode(chunk) : chunk);
      controller.close();
    },
  });
}

const read = (stream: ReadableStream<Uint8Array>) => Array.fromAsync(readEvents(stream));
const delta = (text: string) => ({ event: "delta", data: { text } });

describe("readEvents", () => {
  test("reads events and skips heartbeats", async () => {
    const text = 'event: delta\ndata: {"text":"a"}\n\n: ping\n\nevent: delta\r\ndata: {"text":"b"}\r\n\r\n';
    expect(await read(streamOf(text))).toEqual([delta("a"), delta("b")]);
  });

  test("does not depend on where the chunks are cut, also inside of a letter", async () => {
    const bytes = encoder.encode('event: delta\ndata: {"text":"Салом 👋"}\n\n');
    for (let cut = 1; cut < bytes.length; cut++) {
      expect(await read(streamOf(bytes.slice(0, cut), bytes.slice(cut)))).toEqual([delta("Салом 👋")]);
    }
  });

  test("drops an event that was cut off", async () => {
    expect(await read(streamOf('event: delta\ndata: {"text":"a"}\n\nevent: done\ndata: {'))).toEqual([
      delta("a"),
    ]);
  });

  test("gives up on a silent connection", async () => {
    const cancel = vi.fn();
    const events = readEvents(new ReadableStream({ cancel }), 20);
    await expect(events.next()).rejects.toThrow("silence");
    expect(cancel).toHaveBeenCalled();
  });
});
