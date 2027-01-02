import { beforeEach, describe, expect, test, vi } from "vitest";
import { ApiError, request } from "../../src/api/client";
import { conversationKey, queryClient, type FullConversation, type Message } from "../../src/api/queries";
import { getLive, retry, send, stop, toTurns } from "../../src/state/chatStore";

vi.mock("../../src/api/client", async (original) => ({
  ...(await original<typeof import("../../src/api/client")>()),
  request: vi.fn(),
  getJson: vi.fn(() => Promise.resolve({ items: [], next_cursor: null })),
}));

/** A reply of the server, written piece by piece. */
function reply() {
  let controller!: ReadableStreamDefaultController<Uint8Array>;
  const body = new ReadableStream<Uint8Array>({ start: (c) => void (controller = c) });
  const say = (event: string, data: object) =>
    controller.enqueue(new TextEncoder().encode(`event: ${event}\ndata: ${JSON.stringify(data)}\n\n`));
  return {
    response: new Response(body),
    say,
    drop: () => controller.error(new Error("gone")),
    end: () => controller.close(),
  };
}

const message = (id: string, role: Message["role"], text: string, status: Message["status"] = "complete") =>
  ({ id, role, status, content: [{ type: "text", text }], created_at: "" }) satisfies Message;

let chat = "";
let count = 0;
const posts = () =>
  vi
    .mocked(request)
    .mock.calls.filter(([path]) => path.endsWith("/messages"))
    .map(([, init]) => init?.json);
const saved = () => queryClient.getQueryData<FullConversation>(conversationKey(chat))?.messages ?? [];
const texts = () => toTurns(saved(), getLive(chat)).map((turn) => [turn.role, turn.text, turn.status]);

beforeEach(() => {
  vi.mocked(request).mockReset();
  chat = `chat-${++count}`;
  queryClient.setQueryData(conversationKey(chat), {
    id: chat,
    title: "t",
    summary: null,
    updated_at: "",
    messages: [],
  });
});

describe("a reply", () => {
  test("shows the calls of services, also after it is saved", async () => {
    const { response, say } = reply();
    vi.mocked(request).mockResolvedValue(response);
    send(chat, "taxi?");
    say("delta", { text: "Let me check." });
    for (const id of ["a", "b"])
      say("tool_call", { tool_call_id: id, service: "yandex-go", tool: "estimate_fare" });
    say("tool_result", { tool_call_id: "a", ok: true });
    const states = () => getLive(chat)?.tools.map((row) => row.state);
    await vi.waitFor(() => expect(states()).toEqual(["done", "running"]));
    say("tool_result", { tool_call_id: "b", ok: false });
    say("delta", { text: "16 000" });
    say("done", { message_id: "r1", status: "complete" });
    await vi.waitFor(() => expect(getLive(chat)).toBeNull());
    const turn = toTurns(saved(), null)[1]!;
    expect(turn.text).toBe("Let me check.\n\n16 000");
    const row = { service: "yandex-go", tool: "estimate_fare" };
    expect(turn.tools).toEqual([
      { id: "a", ...row, state: "done" },
      { id: "b", ...row, state: "failed" },
    ]);
  });

  test("goes from busy to writing to saved", async () => {
    const { response, say, end } = reply();
    vi.mocked(request).mockResolvedValue(response);
    send(chat, "hi");
    expect(getLive(chat)).toMatchObject({ state: "thinking", reply: "", error: null });
    say("message_start", { message_id: "r1" });
    say("status", { state: "calling_tool" });
    await vi.waitFor(() => expect(getLive(chat)?.state).toBe("calling_tool"));
    say("delta", { text: "He" });
    say("delta", { text: "llo" });
    await vi.waitFor(() => expect(getLive(chat)).toMatchObject({ state: "writing", reply: "Hello" }));
    say("usage", { tokens_in: 1 });
    say("done", { message_id: "r1", status: "complete" });
    end();
    await vi.waitFor(() => expect(getLive(chat)).toBeNull());
    expect(texts()).toEqual([
      ["user", "hi", "complete"],
      ["assistant", "Hello", "complete"],
    ]);
    expect(saved()[1]?.id).toBe("r1");
  });

  test("a second message waits for the first reply", () => {
    vi.mocked(request).mockResolvedValue(reply().response);
    send(chat, "one");
    send(chat, "two");
    expect(posts()).toHaveLength(1);
  });

  test.each(["drop", "end"] as const)("a lost connection (%s) is repeated with the same id", async (how) => {
    const first = reply();
    vi.mocked(request).mockResolvedValueOnce(first.response);
    send(chat, "hi");
    first.say("delta", { text: "Hel" });
    await vi.waitFor(() => expect(getLive(chat)?.reply).toBe("Hel"));
    first[how]();
    await vi.waitFor(() =>
      expect(getLive(chat)?.error).toEqual({ code: "network", text: null, retryable: true }),
    );

    // Meanwhile the server has saved the question and the piece of the reply.
    const { question } = getLive(chat)!;
    queryClient.setQueryData<FullConversation>(conversationKey(chat), (old) => ({
      ...old!,
      messages: [message(question.id, "user", "hi"), message("r1", "assistant", "Hel", "interrupted")],
    }));
    expect(texts()).toEqual([]);

    const second = reply();
    vi.mocked(request).mockResolvedValueOnce(second.response);
    retry(chat, question);
    expect(getLive(chat)).toMatchObject({ reply: "", error: null });
    second.say("delta", { text: "Hello" });
    second.say("done", { message_id: "r2", status: "complete" });
    await vi.waitFor(() => expect(getLive(chat)).toBeNull());
    expect(posts()).toEqual([question, question]);
    expect(texts()).toEqual([
      ["user", "hi", "complete"],
      ["assistant", "Hello", "complete"],
    ]);
  });

  test("a repeat waits until the server has stopped the old reply", async () => {
    vi.useFakeTimers();
    vi.mocked(request).mockRejectedValueOnce(new ApiError(409, "already_streaming", "busy"));
    vi.mocked(request).mockResolvedValueOnce(reply().response);
    retry(chat, { id: "q", text: "hi" });
    await vi.advanceTimersByTimeAsync(1000);
    expect(posts()).toHaveLength(2);
    expect(getLive(chat)?.error).toBeNull();
    vi.useRealTimers();
  });

  test.each([
    [new ApiError(429, "rate_limited", "wait"), true],
    [new ApiError(429, "budget_exceeded", "full"), false],
    [new ApiError(422, "invalid_request", "bad"), false],
    [new ApiError(409, "already_streaming", "busy"), true],
  ])("a refusal before the reply: %s", async (error, retryable) => {
    vi.mocked(request).mockRejectedValueOnce(error);
    send(chat, "hi");
    await vi.waitFor(() =>
      expect(getLive(chat)?.error).toEqual({ code: error.code, text: error.message, retryable }),
    );
  });

  test("an error event keeps its text", async () => {
    const { response, say } = reply();
    vi.mocked(request).mockResolvedValue(response);
    send(chat, "hi");
    say("error", { code: "refused", message_localized: "no", retryable: false });
    await vi.waitFor(() =>
      expect(getLive(chat)?.error).toEqual({ code: "refused", text: "no", retryable: false }),
    );
  });

  test("stop keeps what was written, also when the server does not answer", async () => {
    const { response, say, drop } = reply();
    vi.mocked(request).mockImplementation((path, init) => {
      if (path.endsWith("/cancel")) return Promise.reject(new ApiError(0, "network"));
      init?.signal?.addEventListener("abort", drop);
      return Promise.resolve(response);
    });
    send(chat, "hi");
    say("delta", { text: "Hel" });
    await vi.waitFor(() => expect(getLive(chat)?.reply).toBe("Hel"));
    stop(chat);
    await vi.waitFor(() => expect(getLive(chat)).toBeNull());
    expect(texts().at(-1)).toEqual(["assistant", "Hel", "interrupted"]);
  });
});

test("of several replies to one question only the last is shown", () => {
  const messages = [
    message("1", "user", "a"),
    message("2", "assistant", "x", "failed"),
    message("3", "assistant", "y"),
    message("4", "tool", "data"),
    message("5", "user", "b"),
  ];
  expect(toTurns(messages, null).map((turn) => turn.id)).toEqual(["1", "3", "5"]);
});

test("calls of a loaded reply", () => {
  const content = [
    { type: "text", text: "Let me check." },
    { type: "tool_use", id: "c1", name: "yandex-go__estimate_fare" },
    { type: "tool_use", id: "c2", name: "yandex-go__transit_route" },
    { type: "tool_result", tool_use_id: "c1", is_error: false },
    { type: "text", text: "16 000" },
  ];
  const [turn] = toTurns([{ ...message("1", "assistant", ""), content }], null);
  expect(turn?.text).toBe("Let me check.\n\n16 000");
  expect(turn?.tools.map((row) => [row.tool, row.state])).toEqual([
    ["estimate_fare", "done"],
    ["transit_route", "failed"], // stopped before the result
  ]);
});
